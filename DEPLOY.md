# Putting Training Hub online (so it works at the gym)

The app goes on **Railway**, a hosting service. Its free plan includes $5 of use a month and needs no credit card, which is plenty for one person. Your code goes on **GitHub** first, because Railway installs apps from there. This takes about 20 minutes, once.

Do steps 1 to 4 on a computer, not your phone.

## 1. Put the code on GitHub

1. Make a free account at https://github.com/signup.
2. Click **+** (top right), then **New repository**.
   - Name: `training-hub`
   - Choose **Private**.
   - Click **Create repository**.
3. On the next page, click the link **uploading an existing file**.
4. Open your unzipped `training-hub` folder. Select **everything inside it**, not the folder itself, and drag it onto the GitHub page. Use Chrome or Edge; they upload sub-folders properly.
   - If you see a `.venv` or `data` folder, leave those two out. They're large and private.
5. Click **Commit changes**.

Check: on the repository page you should see `app`, `tests`, `requirements.txt`, `railway.json` and `README.md` at the top level.

## 2. Create the app on Railway

1. Go to https://railway.com and click **Sign in**, then **Sign in with GitHub**. Allow Railway to see your repositories when it asks. You can limit it to just `training-hub`.
2. Click **New Project**, then **Deploy from GitHub repo**, then **training-hub**.
3. Railway starts building it. The first build fails or shows an error page until step 3 is done. That's expected.

## 3. Add a password and a place to keep your data

In the project, click the **training-hub** box to open its settings.

1. **Variables** tab, then **New Variable**:
   - Name: `TRAINING_HUB_PASSWORD`
   - Value: a password you'll remember. You type it once per device.
   - Without this, the app refuses to open online.
2. **Add a volume.** This is where your workouts are stored. Without it, your data is wiped every time the app updates.
   - Right-click the training-hub box (or press Ctrl/Cmd + K and type "volume"), choose **Attach volume**, and set the mount path to `/data`.
   - The app finds the volume on its own.
3. Railway redeploys automatically. Wait for the box to show **Active** or a green tick.

## 4. Get your web address

1. Open the service's **Settings** tab, find **Networking**, and click **Generate Domain**.
2. You get an address like `training-hub-production-xxxx.up.railway.app`.
3. Open it, enter your password, and you're in.

## 5. Put it on your phone

1. Open that address on your phone and sign in once. It remembers you for a year.
2. Add it to your home screen:
   - iPhone: Safari, then **Share**, then **Add to Home Screen**.
   - Android: Chrome, then **⋮**, then **Add to Home screen**.

## Good to know

- **Moving your data from your computer.** If you already logged workouts in the computer version, there's no automatic transfer yet. Ask Claude for a "restore from export" feature.
- **Cost.** Watch **Usage** in Railway for the first month. If the free $5 runs out, the Hobby plan is $5 a month.
- **Backups.** In the app, open ☰ and then **Excel & imports**. **Download Excel export** now and then.
- **Updating the app later.** Upload the changed files to the same GitHub repository. Railway redeploys on its own, and your data stays on the volume.
