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

| What | Price in Oregon (`us-west-2`) | We use | Per month |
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

**This project's account is on the paid plan.** The credits are used first, and our files cost less than a cent a month.
The account stays open, so the weekly job can keep running. But the card can be charged, so MFA, the budget alerts and
the rule "no access keys" matter even more.

Following this guide yourself? The free plan is the safer start. You can switch from free to paid, but not back.

---

## Part 1 · The account (you, about 20 minutes)

You need an email address, a phone, a payment card, a password manager, and an authenticator app on your phone.

**Create it**

1. Open the [AWS sign-up page](https://signin.aws.amazon.com/signup?request_type=register). AWS has two ways to sign up.
   We need the full one, called **Sign up for AWS (advanced)**. It asks for a **root user email address**. The other one
   signs you in with a Builder ID, and doesn't let you choose where your files are kept.
2. Enter your email and an account name, such as `permits-portfolio`. Type the code that AWS emails you.
3. Choose a long, new password. Let the password manager make and save it.
4. Choose a plan (see [What it costs](#what-it-costs)).
5. Enter your contact details, your card, and the code sent to your phone.
6. If it asks about support, choose the free one, **Basic**.
7. Wait for the email that says the account is ready. It usually takes a few minutes, but can take up to 24 hours.

**Protect it**

8. Sign in at [console.aws.amazon.com](https://console.aws.amazon.com/) as the **root user**.
9. Click your account name (top right) → **Security credentials**.
10. Under **Multi-factor authentication (MFA)**, choose **Assign MFA device** → **Authenticator app**. Scan the code with
    your phone, and type two codes in a row.
11. On the same page, check that **Access keys** is empty. Leave it empty.

**Set the alarm**

12. Search for **Budgets** at the top, and open **Billing and Cost Management → Budgets**.
13. **Create budget** → **Use a template (simplified)** → **Monthly cost budget**.
14. Amount: `5` dollars. Enter your email, then **Create budget**.
15. Make a second one with the template **Zero spend budget**. It warns you as soon as you spend more than the free limits.

> A budget only sends an email. It doesn't stop any spending.

📖 **Root user:** the owner of the account, who can do anything, even close it. We use it only for this part.
**MFA:** a second lock. Someone who steals the password still needs your phone.

## Part 2 · Your everyday login (you, about 10 minutes)

The root user is like the only master key to a building: keep it in a safe. For daily work, you make another key.

1. Still signed in as root, search for **IAM** and open it → **Users** → **Create user**.
2. Name: `portfolio-admin`. Turn on **Provide user access to the AWS Management Console**. Let your password manager make the
   password.
3. Permissions: **Attach policies directly** → tick **AdministratorAccess** → **Create user**.
4. Save the **sign-in URL**, the user name and the password in your password manager.
5. Sign out of root. Sign in with the new URL and user.
6. Give this user MFA too: user name (top right) → **Security credentials** → **Assign MFA device**.

📖 **IAM:** the part of AWS that decides who may do what. **Policy:** a list of what someone may do.

## Part 3 · AWS in your terminal

1. Install the AWS command line program. Windows will ask for permission:

   ```powershell
   msiexec.exe /i https://awscli.amazonaws.com/AWSCLIV2.msi
   ```

2. Close VS Code and open it again, so that it finds the new program. This needs version 2.32 or newer:

   ```powershell
   aws --version
   ```

3. Choose Oregon as the place where everything is kept:

   ```powershell
   aws configure set region us-west-2
   ```

4. Sign in. Your browser opens; choose `portfolio-admin`, **not** root:

   ```powershell
   aws login
   ```

5. Check who you are. The last line should end with `user/portfolio-admin`. The number is your account number, so don't
   share this output:

   ```powershell
   aws sts get-caller-identity
   ```

📖 `aws login` gives your computer a pass that ends by itself after at most 12 hours. That's why we need no access key.

## Part 4 · The private bucket

**Creates:** one bucket, which is like a private folder on the internet. **Cost:** nothing while it's empty.

Run the commands of parts 4 and 5 in the same terminal, from the project folder. `$bucket` and `$account` are only
remembered there.

1. Make a name that nobody else in the world has. The end is random:

   ```powershell
   $bucket = "seattle-permits-etl-" + [guid]::NewGuid().ToString("N").Substring(0, 8); $bucket
   ```

2. Create the bucket in Oregon:

   ```powershell
   aws s3api create-bucket --bucket $bucket --region us-west-2 --create-bucket-configuration LocationConstraint=us-west-2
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

## Part 5 · Let GitHub in without a password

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

### What the role may and may not do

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

To close the whole account, sign in as root → account name → **Account** → **Close account**.

## Sources

- AWS: [sign-up options](https://docs.aws.amazon.com/accounts/latest/reference/sign-up-for-aws.html) ·
  [free and paid plans](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html) ·
  [MFA for the root user](https://docs.aws.amazon.com/IAM/latest/UserGuide/enable-virt-mfa-for-root.html) ·
  [budget templates](https://docs.aws.amazon.com/cost-management/latest/userguide/budget-templates.html) ·
  [`aws login`](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html) ·
  [S3 prices](https://aws.amazon.com/s3/pricing/)
- GitHub: [keyless login to AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws) ·
  [how a repository is identified](https://docs.github.com/en/actions/reference/security/oidc)
