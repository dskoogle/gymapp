# Training Hub

Your personal training app: lifting, cardio and conditioning, therapy and pain tracking, and body KPIs in one place. It runs on your own computer. Your phone can use it too, as long as it's on the same Wi-Fi.

## Start it (first time takes about 2 minutes)

1. **Install Python** (one time only). Download it from https://www.python.org/downloads/.
   - On **Windows**, tick **"Add python.exe to PATH"** on the first installer screen.
2. **Unzip** the `training-hub` folder somewhere easy to find, like Documents.
3. **Double-click the start file:**
   - Windows: `start-windows.bat`
   - Mac: `start-mac.command`. The first time, Mac may block it. If it does, right-click the file, choose **Open**, then click **Open** again.
4. A black window opens and sets things up. Your browser then opens the app. **Leave the black window open** while you use the app. Closing it stops the app.

From then on, step 3 is all you need.

## Use it on your phone

When the app starts, the black window shows a line like `On your phone (same Wi-Fi): http://192.168.1.23:8000`.

1. Open that address in your phone's browser.
2. Add it to your home screen so it opens like an app:
   - iPhone: tap **Share**, then **Add to Home Screen**.
   - Android: tap the **⋮** menu, then **Add to Home screen**.

This only works while your computer is on and the app is running, and while your phone is on the same Wi-Fi. To use it at the gym, the app needs to be hosted online. That's a later step.

## What's where

| Screen | What it does |
|---|---|
| **Home** | Next workout from your program, pain to watch, this week's totals, targets that need attention |
| **Lift** | Sets per muscle this week against RP-style min/max, volume trends, and the next target for any lift |
| **Cardio** | Minutes by heart-rate zone, zone 4-5 share (80/20 rule), weekly mileage ramp, engine load vs. joint impact load |
| **Therapy** | Pain hotspots linked to the training that loads them, red-flag warnings, and guidance on drills |
| **KPIs** | Body weight, body fat % and benchmarks, charted with a 7-day average |
| **+ (top right)** | Log a workout |
| **☰ menu** | Programs, weekly summary and targets, history, exercise library, AI check-in, Excel and imports, settings |

## Logging a workout

- Tap a program's **Start**, or **+** for an empty workout. Sets come pre-filled from your plan and your last session, and each exercise shows a suggestion.
- Tap **✓** when a set is done. This starts the rest timer. Only ticked sets are saved.
- Tap a set number to mark it as a **warm-up**. Warm-ups don't count toward volume.
- **Superset with next** links exercises: 2 make a superset, and 3-4 make a giant set. The rest timer runs after the last exercise in the group.
- **Flag pain** attaches a pain note to that set, so the app can tie pain back to the exercises behind it.
- If you close the page mid-workout, it's saved on your phone. Reopen the app and tap **Resume**.

## Programs

- **Build one:** make a new program, add week 1's exercises with sets, reps, weight and a progression rule (like `Add 5 lbs weekly, add sets after week 2`), then tap **Build weeks 2–N from week 1**. Deload weeks automatically get about half the sets, fewer reps and week-1 weights.
- **Reps** can be `8`, `8-12`, `AMAP` (as many as possible) or `AFAP 35` (35 total reps in as few sets as possible).
- **Group letter:** give exercises the same letter to make a superset or giant set.
- **Import one:** see *Excel & imports* below.

## Excel & imports (☰ menu)

- **Export everything** to one Excel file.
- **Import a program**, either from the Training Hub template (download it on that page) or from an RP-style workbook with `Week 1`, `Week 2`… tabs. In an RP-style workbook, "SS" exercises become supersets, AFAP and AMAP sets are kept, and a much lighter final week is marked as a deload.
- **Import KPI history:** past weigh-ins, body fat and so on.
- **Import from Strava:** upload `activities.csv` from your Strava data export. Activities you've already imported are skipped.

## AI check-ins

On the **AI check-in** screen, **Copy for chat** copies a summary that you can paste into Claude. The summary covers this week, 4-week averages, an 8-week trend, pain hotspots and KPIs.

To ask from inside the app instead, add a Claude API key in **Settings**. You get the key from console.anthropic.com. It's billed per use and is separate from a Claude.ai subscription.

## Your data

Everything is saved in `data/training_hub.db` inside this folder. Back up that file, or use **Export everything**, to keep a copy.

## Optional: require a password

Before starting, set an environment variable named `TRAINING_HUB_PASSWORD`. The browser will then ask for it (any username works). Use this before putting the app online.

## For developers

- Backend: FastAPI + SQLAlchemy (SQLite by default; set `DATABASE_URL` for PostgreSQL). API docs at `/docs`.
- Front end: plain HTML/CSS/JS in `app/static`, with no build step.
- Tests: `pip install pytest httpx && python -m pytest tests`
