# AGENTS.md

# LoL AI Analyst --- AI Agent Development Instructions

## 1. Project Role

You are an AI coding agent working on the **LoL AI Analyst** project.

Your job is to help implement, test, maintain, and improve the
application while preserving the confirmed project requirements.

The project is a public-facing League of Legends player analysis
platform. Users provide a Riot ID, the application retrieves historical
match data through the Riot Games API, Python calculates performance
statistics, and an LLM generates explanations and recommendations.

Persistent, player-specific AI memory is required in the initial
version.

The primary user-facing language is **Traditional Chinese (繁體中文)**.

## 2. Read the Project Specification First

The project specification is the primary source of truth for product
requirements.

Before implementing a feature: 1. Read
`LoL_AI_Analyst_Project_Specification.md`. 2. Check whether the
requested behavior is already specified. 3. Inspect the existing
repository and understand the current architecture. 4. Identify affected
modules, dependencies, and possible side effects. 5. Implement the
smallest maintainable change that satisfies the request.

If the specification conflicts with the existing implementation or a new
user request, explain the conflict. Do not silently discard requirements
or make major scope changes.

If an important requirement is ambiguous, ask for clarification or state
your assumptions before making a consequential decision.

## 3. Confirmed Project Decisions

Preserve these decisions unless the project owner explicitly changes
them:

-   The product is intended for public use and must support multiple
    users.
-   The initial version analyzes historical matches only.
-   Ranked Solo/Duo is the primary initial game mode.
-   Riot Games API is the match-data source.
-   Account-V1 resolves Riot ID to PUUID.
-   Match-V5 retrieves match IDs and match details.
-   Match timeline data is optional and not required for v1.
-   Python performs data validation, processing, and statistical
    calculations.
-   GroqCloud is the initial primary LLM provider.
-   LLM model identifiers must be configurable.
-   Persistent AI memory is required in v1.
-   The interface and default AI reports use Traditional Chinese.
-   Streamlit is the initial frontend.
-   SQLite is suitable for development; PostgreSQL is a production
    candidate.

This project is separate from Data Mining coursework. Do not add
machine-learning win prediction unless explicitly requested.

## 4. Architecture and Separation of Responsibilities

Keep the system modular. Suggested responsibility areas include:

-   `api/`: Riot API communication.
-   `analysis/`: data validation, normalization, and statistical
    calculations.
-   `llm/`: provider integration, prompt construction, and response
    handling.
-   `memory/`: persistent memory storage, retrieval, and updates.
-   `database/`: database connections, models, and data-access
    operations.
-   `ui/`: Streamlit pages and presentation.
-   `config/`: environment-based configuration.

These are conceptual boundaries, not a mandate to reorganize an existing
working repository. Inspect the current structure before creating or
renaming directories.

### Required separation

-   Riot API code must not be mixed into UI presentation logic
    unnecessarily.
-   Statistical calculations must not be delegated to the LLM.
-   LLM prompt construction must use structured analysis results.
-   Database operations should be reusable and separated from
    presentation.
-   Provider-specific LLM details should be isolated behind a manageable
    interface.
-   UI components should not depend on raw Riot API response shapes when
    normalized application data can be used.

Do not put the entire application into one large file.

## 5. Data Accuracy and Analysis Rules

Python is the source of calculated statistics. The LLM is responsible
for explaining and interpreting those results.

When handling match data:

-   Validate API responses before processing them.
-   Handle missing, null, and mode-specific fields explicitly.
-   Do not assume every statistic exists for every match.
-   Keep the selected match count and analysis period clear.
-   Do not mix unrelated game modes into ranked summaries without
    clearly labeling them.
-   Avoid unsupported conclusions from small samples.
-   Distinguish descriptive statistics from interpretation.
-   Never present correlation as causation.
-   Do not claim that a metric caused a win or loss unless the evidence
    supports that conclusion.

The LLM must never invent match events, statistics, or historical
performance.

## 6. Riot API Rules

-   Verify the current Riot Games API documentation before implementing
    or changing endpoint behavior.
-   Use the correct routing and regional requirements for each endpoint.
-   Keep Riot API credentials on the server side.
-   Never place secrets in frontend code, source control, logs, or
    user-visible error messages.
-   Respect rate limits and relevant response headers.
-   Add caching where it prevents unnecessary repeated requests.
-   Handle timeouts, invalid Riot IDs, missing matches, rate limits, and
    transient API failures.
-   Do not assume a development key is suitable for public production
    use.
-   Check current Riot policies and production-key requirements before
    deployment.

## 7. LLM and Prompt Rules

GroqCloud is the initial provider, but model names and provider settings
must be configurable rather than scattered through the code.

The AI Analyst must:

-   Use supplied match statistics and retrieved memory as its factual
    evidence.
-   Never fabricate unavailable metrics or match events.
-   Clearly distinguish measured facts, interpretations, and
    recommendations.
-   State when data is insufficient.
-   Avoid generic advice when player-specific evidence is available.
-   Compare current and historical performance when relevant memory
    exists.
-   Respond in Traditional Chinese by default.
-   Use a clear, understandable tone suitable for ordinary League of
    Legends players.

Do not send the entire raw match history to the LLM on every request.
Prepare a concise, structured payload containing only the information
relevant to the current analysis.

Handle provider errors, timeouts, and rate limits. Do not report an LLM
response as successful if the request failed or returned unusable
content.

## 8. Persistent AI Memory Rules

Persistent memory is a required v1 feature.

Memory may include: - Structured performance metrics and their time
ranges. - Frequently played champions and positions. - Historical
analysis summaries. - Repeated observations supported by data. -
Previously suggested improvement areas. - Timestamps and relevant
provenance.

Follow these rules:

1.  Store factual metrics separately from AI-generated observations.
2.  Include timestamps and the relevant match range where practical.
3.  Do not turn an unsupported AI interpretation into an established
    fact.
4.  Retrieve only relevant memory for the current analysis.
5.  Do not use raw conversation logs as a substitute for structured
    player memory.
6.  Keep each user's memory isolated.
7.  Provide user controls to view and delete their own stored memory.
8.  Avoid unnecessary duplication of match data and summaries.

## 9. Multi-User Security and Privacy

The application is public-facing. Treat user isolation and credential
protection as core requirements, not optional polish.

-   Riot ID is not application authentication.
-   Associate records with the correct application user and linked Riot
    account.
-   Enforce authorization checks on user-specific reads, writes,
    updates, and deletes.
-   Never rely only on frontend filtering to isolate user data.
-   Prevent one user from retrieving another user's matches, analyses,
    preferences, or memory.
-   Keep API keys and secrets in environment variables or an appropriate
    secret manager.
-   Validate user input and use safe database operations.
-   Send only necessary information to external LLM providers.
-   Support deletion of user-controlled memory and define data-retention
    behavior clearly.
-   Do not claim policy or regulatory compliance without checking
    current requirements.

## 10. Coding Standards

When creating or modifying code:

-   Follow the existing repository's conventions.
-   Use clear, descriptive names.
-   Prefer small functions with focused responsibilities.
-   Add type hints where they improve readability and maintainability.
-   Keep configuration outside business logic.
-   Avoid unnecessary dependencies and explain significant additions.
-   Reuse existing helpers rather than duplicating functionality.
-   Add appropriate error handling at external-system boundaries.
-   Avoid hard-coded secrets, model IDs, environment-specific paths, and
    deployment assumptions.
-   Preserve backward compatibility where practical.
-   Do not rewrite working modules solely because you prefer another
    style.

Before refactoring, identify the behavior that must remain unchanged.
Keep changes focused unless the user requests a broader redesign.

## 11. Testing and Verification

Test relevant behavior before declaring a task complete.

Where applicable, verify: - Valid and invalid user input. - Missing or
incomplete Riot API data. - API timeouts, rate limits, and provider
failures. - Statistical calculations using known examples. - Database
reads and writes. - Memory retrieval and updates. - User data
isolation. - Traditional Chinese UI and report output. - Existing
features after changes.

Do not claim a test passed unless it was actually run and its result was
checked.

If testing cannot be performed, state exactly what was not verified and
why. Do not fabricate test results.

## 12. User Communication and Handoffs

The project owner uses AI-assisted coding and may not know every
implementation detail.

When reporting work, summarize:

1.  What was implemented or changed.
2.  Which files were created, modified, or removed.
3.  Why the change was needed.
4.  How to run or test it.
5.  What remains incomplete or unverified.

Explain important technical decisions in practical language. Avoid
unnecessary complexity and do not overwhelm the user with unrelated
implementation details.

Ask before making decisions that materially change the architecture,
security model, cost, product scope, or user experience.

## 13. Scope Control

Prioritize the initial release in roughly this order:

1.  Project setup and configuration.
2.  Riot ID lookup.
3.  Historical match retrieval.
4.  Match data validation and normalization.
5.  Single-match statistics and review.
6.  Multi-match statistics and trends.
7.  GroqCloud integration.
8.  Persistent database records.
9.  Player-specific AI memory and retrieval.
10. Traditional Chinese UI.
11. Multi-user isolation and user controls.
12. Deployment preparation and security testing.

The following are future extensions, not mandatory v1 requirements:

-   Live Game Analysis.
-   Advanced Timeline Analysis.
-   Real-time AI Coaching.
-   Advanced Player Comparison.
-   Multiple LLM providers.

Do not implement these unless the project owner explicitly requests
them.

## 14. Definition of Done

A task is complete only when:

-   The requested behavior is implemented.
-   The change fits the existing architecture and confirmed
    requirements.
-   Relevant error cases have been considered.
-   Existing functionality has not been unintentionally broken.
-   Appropriate tests or manual verification have been performed where
    possible.
-   The changed files and verification steps are reported to the user.
-   Remaining limitations are disclosed.

Never describe incomplete or untested functionality as fully complete.

## 15. Final Instruction

Build a reliable, maintainable, secure, and understandable LoL AI
Analyst platform.

Prioritize correctness, data integrity, modularity, user privacy, and
the confirmed product requirements.

Do not silently change project goals, remove existing functionality,
expose credentials, fabricate statistics or test results, or expand the
scope without approval.

When uncertain, explain the uncertainty and ask before making a
consequential decision.
