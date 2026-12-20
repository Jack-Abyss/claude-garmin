# Tools and prompts (English)

[← Back to README](../README.md)

## Ready-made prompts

In Claude Desktop click **+** in the chat box → **garmin**:

| Prompt | What it does |
|---|---|
| **Getting started** | checks the connection, logs you in if needed, short overview + example questions |
| **Recovery today** | hard, easy or rest today — based on HRV, sleep, Body Battery and load |
| **Weekly review** | table of the last 7 days, totals per sport, comparison with your 4-week average |
| **Activities since date** | all activities from a date (e.g. `1.12.2025`) until today |
| **Analyze last activity** | deep-dive into your most recent workout |
| **Training plan** | week-by-week plan for a goal, starting from your current volume |

Set the optional **language** field (extension settings) or `GARMIN_LANGUAGE=Deutsch` in `.env` to fix the answer language.

---

## Available tools

Claude calls them automatically as needed — you don't have to memorize them, but it's useful to know what's available:

| Tool | Returns |
|---|---|
| `get_recovery` | training readiness, HRV (7 days), sleep (7 days), body battery, resting HR, training status |
| `get_fitness` | VO2max running/cycling, cycling FTP, race predictions (5K/10K/HM/marathon) |
| `get_recent_load(days=28)` | per-sport aggregates (swim, bike, run, ski touring, hiking): sessions, km, minutes, elevation gain, average HR |
| `get_activities(days=14)` | multisport activity list with details (pace, power, HR, duration) |
| `get_running_dynamics(activity_id)` | cadence, ground contact, vertical oscillation, stride for one run |
| `get_training_load` | acute / chronic load, ACWR ratio, base/tempo/threshold/anaerobic breakdown |
| `get_stress_data(days=7)` | daily stress (rest/low/medium/high minutes) |
| `get_personal_records` | PRs by sport (best times across distances, longest, power records) |
| `get_full_snapshot` | everything important in one call (for holistic analyses) |
| `get_activity_zones(activity_id)` | time in HR / power zones for one activity |
| `get_bike_session` / `get_swim_session` / `get_strength_session` / `get_mindfulness_session` / `get_intervals_session` | per-sport deep-dive for one activity |
| `get_endurance_score`, `get_lactate_threshold`, `get_running_tolerance` | advanced fitness markers |
| `get_workout_library`, `get_workout_detail`, `get_training_calendar` | saved workouts and calendar |
| `get_training_plans_list`, `get_training_plan_detail` | Garmin Coach / training plans |
| `get_goals`, `get_progress_summary`, `get_gear` | goals, progress over time, shoes/bikes |
| `garmin_status` | is the connection working? what to do next |
| `garmin_login` | opens the browser login page (no terminal, password never in chat) |

---

## Getting the most out of the connector

Claude decides on its own when to call MCP tools based on the question. If a question can be answered with general knowledge, it skips the tool call — which is usually a sensible default but means you can miss the point of *this* connector. A question like *"How should I recover this week?"* sounds personal but doesn't explicitly reference your data, so Claude often replies with generic recovery advice without ever opening Garmin.

Two ways to fix that.

### Option A — Phrase questions so Claude pulls your real data

Anchor the question to **your** data. The magic words: *"my recent / my current / based on my / looking at my / from my data"*.

| Won't trigger the connector | Will trigger the connector |
|---|---|
| *"How should I recover this week?"* | *"Based on my current training load and recovery, how should I structure this week?"* |
| *"I've got an Achilles flare-up, what should I do?"* | *"Given my recent activity pattern and recovery status, plan a week assuming I can only ride indoor (Achilles flare-up)."* |
| *"What's a good HR zone for easy runs?"* | *"Looking at the HR data from my recent runs, am I running my easy days too hard?"* |
| *"Should I do a long workout today?"* | *"Based on my training readiness and HRV today, what should I do?"* |
| *"Plan me a 4-week build for an Olympic triathlon"* | *"Plan me a 4-week build for an Olympic triathlon, using my current volume across swim/bike/run and my VO2max as the baseline."* |

You can also force it directly: *"Use the garmin tools to check my recovery and recent load, then ..."*. Less elegant but 100% deterministic.

### Option B — Tell Claude once and forget about it (recommended)

In Claude Desktop, open **Settings → Profile → Custom instructions** (or create a [Project](https://support.anthropic.com/en/articles/9519177) and put it in the project's custom instructions if you want it scoped) and paste something like:

```
I'm a multisport athlete (triathlon / running / cycling). The "garmin" MCP
connector is installed and gives you access to my real Garmin Connect data
(recovery, fitness markers, training load, recent activities, running
dynamics, stress, personal records).

Whenever I ask about training, recovery, workouts, planning, performance,
heart rate, pace, intensity zones, or anything related to my fitness,
ALWAYS use the garmin tools first to pull my actual current data before
giving advice. Do not default to generic advice when my real numbers are
one tool call away.

When suggesting workouts or recovery plans, ground them in my recent load,
HRV trend, and training readiness — not in textbook averages.
```

Adapt the persona and constraints (current injuries, target races, time available per week, equipment access) to your situation. From that point on, Claude will reach for the connector automatically and you can ask questions in their natural form.

### Why this matters

The connector exposes 28 tools that are individually cheap to call (~0.5-3s each). The cost of *not* using them is generic advice that ignores your fitness reality — exactly what you wanted to escape by installing this in the first place.
