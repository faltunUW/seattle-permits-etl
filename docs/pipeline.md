# How the system works

Read it from top to bottom. Solid boxes work today. The dashed box is step 11, which isn't built yet.

```mermaid
flowchart TB
    subgraph START["Who starts it"]
        direction LR
        YOU["You, in the terminal<br/>run --target s3"]
        JOB["GitHub, every week<br/>(step 11, not built yet)"]
    end

    subgraph CITY["City of Seattle websites"]
        direction LR
        PERMITS["About 195,000<br/>building permits"]
        HOODS["94 neighborhood<br/>shapes"]
    end

    subgraph PIPE["The pipeline: our Python code"]
        direction TB
        FETCH["1 · Fetch<br/>get last week's table"]
        EXTRACT["2 · Extract<br/>download today's data"]
        RAWUP["3 · Upload raw<br/>save the untouched download"]
        STAGE["4 · Stage<br/>clean names, dates, numbers"]
        SPATIAL["5 · Spatial<br/>add map points, neighborhoods, marks"]
        CURATE["6 · Curate<br/>merge with last week's table"]
        LOAD["7 · Load<br/>build the database, run 6 SQL checks"]
        REPORT["8 · Report<br/>write the report, draw the map"]
        PASSED{"Did every<br/>check pass?"}
        TABLEUP["9 · Upload table<br/>replace the table in the bucket"]
        KEEP["Stop here<br/>the last good table stays"]
        FETCH --> EXTRACT --> RAWUP --> STAGE --> SPATIAL --> CURATE --> LOAD --> REPORT --> PASSED
        PASSED -- yes --> TABLEUP
        PASSED -- no --> KEEP
    end

    subgraph AWS["Your private AWS bucket"]
        direction LR
        RAW[("raw/<br/>every download,<br/>kept 90 days")]
        TABLE[("curated/<br/>the final table")]
    end

    START --> FETCH
    CITY --> EXTRACT
    RAWUP --> RAW
    TABLEUP --> TABLE
    TABLE -. "read at the start of the next run" .-> FETCH

    classDef person fill:#fff3d6,stroke:#b7791f,color:#1f2933
    classDef city fill:#e3f1e5,stroke:#3b7d4a,color:#1f2933
    classDef code fill:#e4edfb,stroke:#3565a8,color:#1f2933
    classDef cloud fill:#f1e6fa,stroke:#7a4aa5,color:#1f2933
    classDef stop fill:#fbe5e3,stroke:#b2413a,color:#1f2933
    classDef later fill:#ffffff,stroke:#8a94a0,color:#1f2933,stroke-dasharray:5 4
    class YOU person
    class JOB later
    class PERMITS,HOODS city
    class FETCH,EXTRACT,RAWUP,STAGE,SPATIAL,CURATE,LOAD,REPORT,PASSED,TABLEUP code
    class RAW,TABLE cloud
    class KEEP stop
```

## The same thing in words

1. **Fetch:** get the final table from the bucket. GitHub's computers start empty, so they can't remember last week.
2. **Extract:** download today's permits and the neighborhood shapes from the city.
3. **Upload raw:** save that download in the bucket right away, exactly as it came.
4. **Stage:** clean it. Clear names, real dates, real numbers.
5. **Spatial:** put each permit on the map, find its neighborhood, and mark problems.
6. **Curate:** merge with last week's table. New permits are added, changed ones updated, vanished ones kept and marked.
7. **Load:** put the table in a database, and ask it six questions in SQL to see if anything is wrong.
8. **Report:** write one page that says whether the data can be trusted, and draw the map.
9. **Upload table:** only if every check passed, replace the table in the bucket.

Without AWS (`run`, or `run --target local`), steps 1, 3 and 9 are skipped, and the files stay in `data/` on your computer.

## Where each part lives

| Part | File |
|---|---|
| The order of the steps | `src/permits_etl/run.py` |
| Extract, stage, spatial, curate, load, report | A file with that name in `src/permits_etl/` |
| Fetch and both uploads | `src/permits_etl/storage.py` |
| The commands you type | `src/permits_etl/cli.py` |
| The SQL checks | `src/permits_etl/checks/` |
| Checking the code at GitHub | `.github/workflows/ci.yml` |
