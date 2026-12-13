# LoL AI Analyst --- Project Specification

**Version:** 1.1\
**Status:** Initial development specification\
**Primary language:** Traditional Chinese (繁體中文)

------------------------------------------------------------------------

## 1. Project Overview

### 1.1 Project Goal

Build a public-facing League of Legends (LoL) player analysis platform.
A user provides their Riot ID, the application retrieves their
historical match data through the Riot Games API, Python processes the
match data and calculates performance metrics, and an LLM explains the
results in natural language.

The platform must also provide persistent AI memory. It should retain
useful summaries and structured performance information so that future
analyses can compare a player's current performance with their previous
results.

This is a player-analysis and reflection tool, not an automated
win-prediction system.

### 1.2 Target Users

The intended users are members of the public who play League of Legends,
not only the project developer.

The application must therefore consider: - Multiple independent users. -
Separation of each user's account-linked data and AI memory. - API rate
limits and caching. - Safe handling of API credentials and user data. -
Clear errors and understandable user-facing explanations.

### 1.3 Initial Scope

The first version focuses on **historical match analysis**.

Live Game Analysis, real-time coaching, and advanced timeline-based
analysis are not required for the initial release. They may be
considered as future extensions.

### 1.4 Confirmed Product Decisions

  Area                            Decision
  ------------------------------- --------------------------------------------
  Product                         Public-facing LoL player analysis platform
  Initial analysis scope          Historical matches only
  Data provider                   Riot Games API
  Primary game mode               Ranked Solo/Duo
  Statistical processing          Python
  Initial LLM provider            GroqCloud
  Persistent AI memory            Required in v1
  Interface language              Traditional Chinese
  Frontend                        Streamlit
  Development database            SQLite
  Production database candidate   PostgreSQL

------------------------------------------------------------------------

## 2. Main User Workflow

1.  The user opens the platform.
2.  The user identifies themselves through the application's
    user/account mechanism.
3.  The user enters a Riot ID (game name and tagline).
4.  The backend resolves the Riot ID to a PUUID using Account-V1.
5.  The backend retrieves recent match IDs and match details through
    Match-V5.
6.  Python validates and processes the match data.
7.  The analysis engine calculates individual-match and aggregate
    performance metrics.
8.  The memory manager retrieves relevant historical analyses and player
    memory.
9.  The LLM receives structured statistics and relevant memory, then
    generates a Traditional Chinese analysis.
10. The application displays the results and stores the analysis record.
11. Useful structured information and a compact summary are added to the
    player's persistent AI memory.

The Riot ID identifies a League of Legends account; it is **not, by
itself, authentication for the application**. A public multi-user
application needs its own user identity and authorization mechanism.

------------------------------------------------------------------------

## 3. System Architecture

### 3.1 Proposed Components

  -----------------------------------------------------------------------
  Component                           Responsibility
  ----------------------------------- -----------------------------------
  Frontend                            Streamlit pages, forms, charts, and
                                      report display

  Backend / application services      Coordinate user requests and
                                      application workflows

  Riot API client                     Resolve Riot IDs and retrieve match
                                      data

  Analysis Engine                     Validate data and calculate
                                      statistics

  LLM Manager                         Build prompts and communicate with
                                      GroqCloud

  Memory Manager                      Save, retrieve, and update
                                      persistent player memory

  Database layer                      Persist users, accounts, matches,
                                      analyses, and memory

  Configuration                       Load environment variables and
                                      application settings
  -----------------------------------------------------------------------

The exact directory structure may evolve during implementation, but
responsibilities should remain separated.

### 3.2 Data Flow

``` text
User
  |
  v
Streamlit UI
  |
  v
Application / Backend Services
  |
  +--> Riot API Client
  |      |
  |      +--> Account-V1: Riot ID -> PUUID
  |      |
  |      +--> Match-V5: Match IDs -> Match Details
  |
  +--> Analysis Engine (Python)
  |      |
  |      +--> Validate and normalize data
  |      +--> Calculate match and multi-match metrics
  |
  +--> Memory Manager
  |      |
  |      +--> Retrieve relevant historical memory
  |
  +--> LLM Manager (GroqCloud)
  |      |
  |      +--> Generate explanations and recommendations
  |
  +--> Database
         |
         +--> Save match data and analysis records
         +--> Update persistent player memory
```

### 3.3 Architectural Requirements

-   Keep Riot API communication separate from statistical calculations.
-   Keep statistical calculations separate from LLM prompt construction.
-   Keep database access behind a reusable data-access layer.
-   Keep LLM provider configuration centralized.
-   Avoid coupling UI components directly to Riot API response
    structures.
-   Make components testable independently where practical.

------------------------------------------------------------------------

## 4. Riot Games API Integration

### 4.1 Required API Areas

The initial implementation is expected to use:

-   **Account-V1:** Resolve a Riot ID (game name and tagline) into a
    PUUID.
-   **Match-V5:** Retrieve match IDs associated with a PUUID and
    retrieve match details.

Match-V5 Timeline data is optional and is not required for the initial
release.

Always verify current Riot Games API documentation, routing
requirements, endpoint parameters, and access policies during
implementation. Do not assume that old examples or hard-coded regional
routing choices remain correct.

### 4.2 Initial Match Scope

Ranked Solo/Duo is the primary mode for the first version.

The implementation should identify match queue/type correctly and avoid
silently mixing unrelated modes into ranked performance summaries. Other
modes may be supported later or shown separately if the data model and
UI make the distinction clear.

### 4.3 Useful Match Fields

Where available in the API response, the analysis may use:

-   Match ID and match timestamp.
-   Game mode / queue information.
-   Game duration.
-   Champion.
-   Team and participant identity.
-   Win/loss result.
-   Kills, deaths, assists (K/D/A).
-   Damage dealt to champions.
-   Gold earned.
-   Minions killed.
-   Vision score.
-   Wards placed and wards killed.
-   Champion level.
-   Objective-related statistics, when reliably available.

Not every field is guaranteed to exist or be meaningful in every mode or
match. Handle missing, null, or mode-specific fields explicitly.

### 4.4 API Reliability and Limits

-   Keep Riot API keys on the server side.
-   Never expose API keys in browser-visible code or public
    repositories.
-   Respect Riot API rate limits and response headers.
-   Implement reasonable caching to avoid repeatedly requesting the same
    match data.
-   Handle timeouts, transient failures, invalid Riot IDs, unavailable
    matches, and rate-limit responses.
-   Avoid unnecessary repeated calls.
-   Confirm production API-key eligibility and Riot policy requirements
    before public deployment.

------------------------------------------------------------------------

## 5. Data Processing and Statistical Analysis

### 5.1 Responsibilities

Python is responsible for data cleaning, validation, aggregation, and
statistical calculations. The LLM should interpret the structured
results rather than independently inventing or recalculating basic
statistics.

### 5.2 Single-Match Analysis

A single-match report may include:

-   Match result and champion.
-   Role/position when reliably available.
-   K/D/A and KDA-related metrics.
-   Damage and gold statistics.
-   Farming and vision statistics.
-   Game duration.
-   Contextual comparison with the player's own historical performance,
    when enough history exists.

### 5.3 Multi-Match Analysis

The platform should support analysis across a selected set of recent
historical matches.

Potential metrics include:

-   Win rate.
-   Average K/D/A and KDA.
-   Champion and position usage.
-   Performance by champion.
-   Performance by position.
-   Average damage, gold, farming, and vision metrics.
-   Differences between wins and losses.
-   Recent performance trends.
-   Changes compared with earlier analysis periods.

The selected match count and filters should be visible to the user so
the analysis has clear context.

### 5.4 Statistical Cautions

-   Clearly state the number of matches used.
-   Do not overstate conclusions from small samples.
-   Distinguish descriptive statistics from interpretations.
-   Correlation does not establish causation.
-   Avoid claiming that a particular metric caused a win or loss unless
    the evidence genuinely supports that claim.
-   Explain when a metric is unavailable or unsuitable for a particular
    match type.

------------------------------------------------------------------------

## 6. Generative AI Integration

### 6.1 Provider

GroqCloud is the initial primary inference provider.

The application should: - Keep the model identifier configurable. - Keep
the API key in an environment variable. - Centralize provider-specific
request logic. - Handle rate limits, timeouts, and provider errors. -
Avoid scattering Groq-specific code throughout analysis and UI modules.

The architecture should allow another provider to be added later without
rewriting the analysis engine.

### 6.2 AI Analyst Features

The initial AI experience should support:

1.  **Match Review:** Explain an individual match using its available
    statistics.
2.  **Performance Evaluation:** Summarize performance across multiple
    matches.
3.  **Champion Analysis:** Review results and trends for frequently
    played champions.
4.  **Long-term Performance Analysis:** Compare current results with
    relevant historical records and memory.
5.  **Improvement Suggestions:** Offer practical, evidence-based
    suggestions grounded in the supplied data.

### 6.3 LLM Input and Output Rules

Python should prepare a structured payload containing relevant metrics,
match context, and retrieved memory.

The LLM must: - Use supplied statistics as the factual basis. - Never
fabricate match events or unavailable metrics. - Clearly distinguish
facts, interpretations, and recommendations. - State when the sample
size or available data is insufficient. - Avoid presenting correlation
as causation. - Respond in Traditional Chinese by default. - Prefer
player-specific observations over generic advice when evidence is
available.

The system should not send the player's entire raw match history to the
LLM on every request. Send only the relevant structured information and
compact memory needed for the current task.

------------------------------------------------------------------------

## 7. Persistent AI Memory

### 7.1 Requirement

Persistent AI memory is a required feature of the initial version, not
merely a future enhancement.

The purpose is to let the system understand how a player's performance
changes over time and make later analyses more useful.

### 7.2 Information to Retain

Potential memory fields include:

-   Historical analysis summaries.
-   Structured performance metrics over defined periods.
-   Frequently played champions.
-   Frequently played positions.
-   Repeated observations supported by match data.
-   Previously suggested improvement areas.
-   Analysis timestamps and the match range used.

### 7.3 Memory Workflow

1.  Complete the current statistical analysis.
2.  Retrieve relevant memory for the player.
3.  Provide the LLM with current metrics and selected historical
    context.
4.  Generate the analysis.
5.  Save the analysis record.
6.  Update structured memory and a compact summary, while preserving the
    distinction between measured facts and AI-generated interpretations.

### 7.4 Memory Design Principles

-   Do not treat raw chat history as the memory system.
-   Store structured facts separately from generated observations.
-   Include timestamps and provenance where practical.
-   Avoid storing unsupported claims as established facts.
-   Retrieve only relevant memory for each analysis.
-   Prevent cross-user memory access.
-   Allow users to view and delete their own stored memory.

### 7.5 Database Options

-   SQLite is suitable for local development and early prototyping.
-   PostgreSQL is a candidate for a public deployment with multiple
    users and concurrent access.

The final production choice should be based on deployment needs and
operational constraints.

### 7.6 Suggested Tables

Possible initial entities include:

  Table                  Purpose
  ---------------------- -------------------------------------------
  `users`                Application user identities
  `player_accounts`      Riot accounts linked by users
  `matches`              Retrieved match-level records
  `match_participants`   Participant-level match statistics
  `analysis_records`     Generated analysis history and metadata
  `player_memories`      Structured long-term memory and summaries
  `user_preferences`     User settings and analysis preferences

The exact schema should be designed after reviewing the intended
user/account relationship and data-retention requirements. Avoid
unnecessary duplication.

------------------------------------------------------------------------

## 8. User Interface

The initial UI should use Traditional Chinese.

Suggested pages or sections:

### 8.1 Dashboard

-   Linked Riot account.
-   Recent match overview.
-   Key performance metrics.
-   Recent AI analysis summary.

### 8.2 Match Detail

-   Individual match information.
-   Champion and result.
-   Available performance statistics.
-   AI-generated match review.

### 8.3 AI Analyst

-   Multi-match analysis.
-   Performance trends.
-   Champion and position analysis.
-   Evidence-based improvement suggestions.

### 8.4 Player History

-   Historical analysis records.
-   Performance comparisons across time periods.
-   Relevant match history.

### 8.5 AI Memory

-   View saved memory summaries.
-   Review stored player observations.
-   Delete the user's own memory when desired.

### 8.6 Settings

-   Linked Riot account management.
-   Analysis preferences.
-   User data and memory controls.
-   Application settings that are safe to expose.

These are proposed UI areas; implementation may adjust navigation and
page composition while preserving the required capabilities.

------------------------------------------------------------------------

## 9. Technology Stack

  Area                            Initial choice
  ------------------------------- -------------------
  Programming language            Python
  Game data                       Riot Games API
  HTTP client                     Requests or HTTPX
  Data processing                 Pandas, NumPy
  LLM provider                    GroqCloud
  Frontend                        Streamlit
  Charts                          Plotly
  Development database            SQLite
  Production database candidate   PostgreSQL
  Configuration                   python-dotenv

Do not add dependencies without a clear reason. Explain the purpose of
significant new dependencies.

------------------------------------------------------------------------

## 10. Public Deployment, Privacy, and Security

Because the platform is intended for public users, deployment design
must account for:

-   Separate application user identity and Riot account identity.
-   Authorization checks on every user-specific data operation.
-   Isolation of matches, analysis records, and memory.
-   Server-side storage of Riot and LLM credentials.
-   Request throttling and API caching.
-   Input validation and safe database access.
-   Clear handling of API and LLM provider errors.
-   Data minimization when sending information to an LLM.
-   User-accessible data and memory deletion.
-   Review of Riot Games API policies and the terms of any hosting or
    LLM provider before public release.

Do not claim compliance with a provider's policies without checking the
current requirements.

------------------------------------------------------------------------

## 11. Development Roadmap

A practical implementation order is:

1.  **Project setup:** Create the Python environment, configuration,
    repository structure, and basic Streamlit app.
2.  **Riot integration:** Implement Riot ID lookup and match retrieval.
3.  **Data processing:** Normalize match data and calculate initial
    metrics.
4.  **Single-match analysis:** Display match details and a first
    statistical report.
5.  **Multi-match analysis:** Add aggregate metrics, filters, and
    visualizations.
6.  **LLM integration:** Connect GroqCloud and generate grounded
    Traditional Chinese reports.
7.  **Database:** Persist users, linked accounts, matches, and analysis
    records.
8.  **AI memory:** Implement structured memory storage, retrieval,
    update, and user controls.
9.  **Frontend refinement:** Complete the main pages and error states.
10. **Public deployment preparation:** Review user isolation,
    credentials, rate limits, privacy, and provider policies.
11. **Testing:** Verify normal flows, failure cases, and multi-user
    separation.

The order may be adjusted when technical dependencies require it, but
avoid skipping security and data-isolation work before public
deployment.

------------------------------------------------------------------------

## 12. Future Extensions

The following are not mandatory for v1:

-   Live Game Analysis.
-   Match Timeline Analysis.
-   Personalized AI Coach.
-   Advanced Player Comparison.
-   Multi-LLM provider support.
-   More detailed role- or champion-specific analytical modules.

Add these only after the initial requirements are working or when the
project owner explicitly changes the scope.

------------------------------------------------------------------------

## 13. Success Criteria

The initial version can be considered functionally complete when it can:

-   Accept and resolve a valid Riot ID.
-   Retrieve historical match IDs and match details.
-   Identify the intended match scope and handle other modes
    appropriately.
-   Calculate and display useful single-match statistics.
-   Calculate and display multi-match performance metrics.
-   Generate grounded single-match and multi-match analysis through
    GroqCloud.
-   Respond in Traditional Chinese by default.
-   Save historical analysis records.
-   Persist and retrieve player-specific AI memory.
-   Compare current performance with relevant historical context.
-   Let users view and delete their own memory.
-   Keep users' data and memory isolated.
-   Handle invalid input, missing data, API failures, and LLM errors
    gracefully.
-   Keep API credentials out of frontend code and public repositories.
-   Pass basic deployment and security checks before public release.

------------------------------------------------------------------------

## 14. Notes for AI-Assisted Development

-   This project is separate from any Data Mining coursework.
-   Do not add machine-learning win prediction unless explicitly
    requested.
-   The confirmed design is historical-match analysis, public users,
    persistent AI memory, Traditional Chinese UI, Riot API data, Python
    statistical processing, and GroqCloud as the initial LLM provider.
-   Keep modules small and responsibilities clear.
-   Verify current API documentation rather than relying on assumptions.
-   Preserve working features when adding new ones.
-   Treat future extensions as optional.
-   Explain significant design choices and any unverified behavior.
-   If an implementation decision would materially change the scope,
    cost, security, or architecture, ask the project owner first.
