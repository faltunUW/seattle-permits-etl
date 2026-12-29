# AWS setup

How to create the private storage for this pipeline, and let GitHub use it without a password. Checked against the AWS
and GitHub documentation on 2026-12-24. Websites change, so a button may have a slightly different name.

**You never need this to run the pipeline.** Without AWS, it keeps its files in `data/` on your own computer.

## Safety rules

- Passwords, card numbers and access keys go only into the AWS website or a password manager. Never into a chat, a file
  in this project, or a screenshot.
- **Never create an access key.** We don't need one anywhere. If a page offers it, close the page.
- The AWS account number isn't a password, but we keep it out of the repository too.

## What it costs

| What | Price in Ohio (`us-east-2`) | We use | Per month |
|---|---|---|---|
| Storage | $0.023 per GB | about 0.3 GB | less than $0.01 |
| Uploading or listing | $0.005 per 1,000 requests | a few dozen | less than $0.01 |
| Login rules, budget alert | free | | $0 |

New customers get $100 in credits and choose one of two plans:

| | Free plan | Paid plan |
|---|---|---|
| Can it charge your card? | **No** | Yes, for anything above the credits |
| Ends | After 6 months, or when the credits are used up | Never |
| When it ends | The account closes. The data is deleted after 90 more days | |

Our files cost less than a cent a month on either plan. You can switch from free to paid, but not back. To see which plan
you have, open [AWS Settings](https://settings.aws.com) → **Billing**. An **Upgrade** button means the free plan.

---

## Part 1 · The account (you, about 15 minutes)

AWS has two kinds of accounts. This guide is for the **new AWS experience**: you sign in with your own email or with
Google, and AWS chooses the region from your address (for the US, Ohio). There's no "root user".

**Check it**

1. Open [AWS Settings](https://settings.aws.com) → **Project** → **Additional Info**. The region should be `us-east-2`. If
   yours is different, use yours wherever this guide says `us-east-2`.
2. Open **Billing**, and see which plan you have. Don't click **Upgrade** or **Activate advanced features**: neither can
   be undone, and we don't need them.

**Protect it**

3. In AWS Settings, open **Manage security and sign-in** → **Register device** → **Authenticator app** → **Show QR code**.
   Scan it with your phone, type the code, and choose **Assign MFA**.
4. If you sign in with Google, Apple, GitHub or Amazon, turn on the two-step login there instead.
5. Add a second device if you can. If you lose all of them, AWS can't give you the account back.

**Set the alarm**

6. In the [AWS Console](https://console.aws.amazon.com/), search for **Budgets**, and open **Billing and Cost Management →
   Budgets**.
7. **Create budget** → **Use a template (simplified)** → **Monthly cost budget**. Amount: `5` dollars. Enter your email,
   then **Create budget**.
8. Make a second one with the template **Zero spend budget**. It warns you as soon as you spend more than the free limits.

> A budget only sends an email. It doesn't stop any spending.

📖 **MFA:** a second lock. Someone who steals the password still needs your phone. **Region:** the place where AWS keeps
your files.

## Part 2 · AWS in your terminal

1. Install the AWS command line program. Windows will ask for permission:

   ```powershell
   msiexec.exe /i https://awscli.amazonaws.com/AWSCLIV2.msi
   ```

2. Close VS Code and open it again, so that it finds the new program. This needs version 2.32 or newer:

   ```powershell
   aws --version
   ```

3. Choose Ohio as the place where everything is kept:

   ```powershell
   aws configure set region us-east-2
   ```

4. Sign in. Your browser opens; choose your project:

   ```powershell
   aws login
   ```

5. Check that it worked. It should answer with three lines and no error. They contain your account number, so don't share
   them:

   ```powershell
   aws sts get-caller-identity
   ```

📖 `aws login` gives your computer a pass that ends by itself after at most 12 hours. That's why we need no access key.

## Part 3 · The private bucket

**Creates:** one bucket, which is like a private folder on the internet. **Cost:** nothing while it's empty.

Run the commands of parts 3 and 4 in the same terminal, from the project folder. `$bucket` and `$account` are only
remembered there.

1. Make a name that nobody else in the world has. The end is random:

   ```powershell
   $bucket = "seattle-permits-etl-" + [guid]::NewGuid().ToString("N").Substring(0, 8); $bucket
   ```

2. Create the bucket in Ohio:

   ```powershell
   aws s3api create-bucket --bucket $bucket --region us-east-2 --create-bucket-configuration LocationConstraint=us-east-2
   ```

3. Block every kind of public access. This is already the default, but we make sure:

   ```powershell
   aws s3api put-public-access-block --bucket $bucket --public-access-block-configuration "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"
   ```

4. Delete raw copies after 90 days, so the storage can't keep growing ([`lifecycle.json`](../aws/lifecycle.json)):

   ```powershell
   aws s3api put-bucket-lifecycle-configuration --bucket $bucket --lifecycle-configuration file://aws/lifecycle.json
   ```

5. Check it. All four lines should say `true`:

   ```powershell
   aws s3api get-public-access-block --bucket $bucket
   ```

## Part 4 · Let GitHub in without a password

**Creates:** one identity provider and one role. **Cost:** free.

Think of a visitor desk. GitHub shows a badge that says "I'm the `main` branch of this repository". AWS checks the badge,
and hands out a pass that works for one hour and opens one door. No password is stored anywhere. This is called **OIDC**.

1. Tell AWS to accept badges from GitHub:

   ```powershell
   aws iam create-open-id-connect-provider --url https://token.actions.githubusercontent.com --client-id-list sts.amazonaws.com
   ```

2. Fill in your account number and bucket name. The results go to `private/`, which git ignores:

   ```powershell
   $account = aws sts get-caller-identity --query Account --output text
   ```

   ```powershell
   New-Item -ItemType Directory -Force private/aws | Out-Null
   ```

   ```powershell
   (Get-Content aws/trust-policy.json -Raw).Replace("ACCOUNT_ID", $account) | Set-Content -Encoding ascii private/aws/trust-policy.json
   ```

   ```powershell
   (Get-Content aws/permissions.json -Raw).Replace("BUCKET_NAME", $bucket) | Set-Content -Encoding ascii private/aws/permissions.json
   ```

3. Create the role. The first file says **who** may use it ([`trust-policy.json`](../aws/trust-policy.json)):

   ```powershell
   aws iam create-role --role-name seattle-permits-etl-github --assume-role-policy-document file://private/aws/trust-policy.json --max-session-duration 3600
   ```

4. The second file says **what** it may do ([`permissions.json`](../aws/permissions.json)):

   ```powershell
   aws iam put-role-policy --role-name seattle-permits-etl-github --policy-name pipeline-files --policy-document file://private/aws/permissions.json
   ```

5. Tell GitHub the names. They aren't passwords, but as "secrets" they're hidden in the public logs:

   ```powershell
   gh secret set AWS_ROLE_ARN --body "arn:aws:iam::${account}:role/seattle-permits-etl-github"
   ```

   ```powershell
   gh secret set AWS_BUCKET --body $bucket
   ```

   The role also has an internal ID, and an account number can be worked out from it. The weekly run needs to know it, to
   hide it in the logs:

   ```powershell
   gh secret set AWS_ROLE_ID --body (aws iam get-role --role-name seattle-permits-etl-github --query Role.RoleId --output text)
   ```

## Part 5 · Use it

**Creates:** about 35 MB of files in the bucket. **Cost:** less than a cent a month.

1. Tell the pipeline which bucket to use. This is only remembered in this terminal. `aws s3 ls` shows the name again:

   ```powershell
   $env:AWS_BUCKET = $bucket
   ```

2. Run everything, and keep the files in the bucket too:

   ```powershell
   uv run python -m permits_etl run --target s3
   ```

3. Ask the table in the bucket how many permits it has:

   ```powershell
   uv run python -m permits_etl cloud
   ```

## What the role may and may not do

| May | May not |
|---|---|
| List the files in this one bucket | See any other bucket |
| Read and write under `raw/` and `curated/` | Delete anything, or make anything public |
| Be used by the `main` branch of this repository | Be used by a copy (fork), a pull request or another branch |

## How to remove everything

First empty and delete the bucket. **This deletes the files for good:**

```powershell
aws s3 rb "s3://$bucket" --force
```

Then the role and the identity provider:

```powershell
aws iam delete-role-policy --role-name seattle-permits-etl-github --policy-name pipeline-files
```

```powershell
aws iam delete-role --role-name seattle-permits-etl-github
```

```powershell
aws iam delete-open-id-connect-provider --open-id-connect-provider-arn "arn:aws:iam::${account}:oidc-provider/token.actions.githubusercontent.com"
```

To close the whole account: [AWS Settings](https://settings.aws.com) → **Project**. Close the project first, then choose
**Actions** → **Close management account**.

## Sources

- AWS: [sign-up options](https://docs.aws.amazon.com/accounts/latest/reference/sign-up-for-aws.html) ·
  [free and paid plans](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html) ·
  [MFA](https://docs.aws.amazon.com/accounts/latest/reference/register-mfa-devices.html) ·
  [regions](https://docs.aws.amazon.com/accounts/latest/reference/project-regions.html) ·
  [budget templates](https://docs.aws.amazon.com/cost-management/latest/userguide/budget-templates.html) ·
  [`aws login`](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html) ·
  [S3 prices](https://aws.amazon.com/s3/pricing/)
- GitHub: [keyless login to AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws) ·
  [how a repository is identified](https://docs.github.com/en/actions/reference/security/oidc)
