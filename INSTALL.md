# How to install Job Hunter

This guide takes you through every step, from downloading the program to your first job search. You do not need to know anything about computers: follow the steps in order.

It takes about 20 minutes.

> [!WARNING]
> - **Job portals may block your account** if they detect automated applications. LinkedIn forbids them in its terms of use. Job Hunter waits between applications and has a daily limit, but the risk remains.
> - **Job Hunter submits applications in your name.** Review your CVs before you start, and watch the first applications.
> - **Your CV and profile are sent to the AI you choose.**

## Before you start

You need:

1. **A computer** with Windows 10, Windows 11, or Linux (Debian, Ubuntu, Linux Mint, Arch, Manjaro or similar). Mac is not supported yet.
2. **Internet.**
3. **An AI account**, one of these:
   - **Claude** (recommended): a Claude account with a plan that includes Claude Code. It is the only option that can submit applications for you.
   - **ChatGPT**: an account with a plan that includes Codex. It can search and create CVs, but not apply.
   - **Another AI service** with an API key, if you already use one.
4. **Google Chrome**, only if you want Job Hunter to apply for you. Download it from https://www.google.com/chrome if you do not have it.

---

## Step 1. Download the installer

1. Open this page in your web browser: **https://github.com/simetb/job-hunter/releases/latest**
   - If it says "404" or "Page not found", sign in to GitHub with the account that was invited to the project. If nobody invited you, ask the person who shared Job Hunter with you to send you the file directly, and continue at step 3 below.
2. Scroll down to **Assets** and click the file for your computer:

| Your computer | File to click |
|---|---|
| Windows 10 or 11 | `JobHunter-1.2.0-setup.exe` |
| Debian, Ubuntu, Linux Mint, Pop!_OS, elementary OS | `job-hunter_1.2.0_all.deb` |
| Arch, Manjaro, EndeavourOS, Omarchy | `job-hunter-1.2.0-1-any.pkg.tar.zst` |

3. Wait until the download finishes. The file is saved in your **Downloads** folder (on a computer in Spanish it is called **Descargas**).

Now go to the part for your computer: [Windows](#step-2-windows-install-it) or [Linux](#step-2-linux-install-it).

---

## Step 2 (Windows). Install it

1. Open the **Downloads** folder: press the **Windows** key and the **E** key together, then click **Downloads** in the list on the left.
2. Double-click **JobHunter-1.2.0-setup.exe**.
3. A blue window may appear saying **"Windows protected your PC"**. This happens because the program is new, not because it is dangerous.
   1. Click **More info**.
   2. Click **Run anyway**.
4. The installer opens. Click **Next**, wait while it copies the files, and click **Finish**. Leave **Open Job Hunter** ticked.

It does not ask for an administrator password, and it does not need anything else installed.

To open it later: double-click **Job Hunter** on your desktop, or press the **Windows** key, type **Job Hunter** and press **Enter**.

Continue at [Step 3](#step-3-choose-your-ai).

> [!NOTE]
> If your browser refuses to keep the download ("not commonly downloaded"), click the three dots next to the download and choose **Keep**, then **Show more** and **Keep anyway**.

---

## Step 2 (Linux). Install it

You will type two short commands. Do not worry: you only copy and paste them.

1. **Open a terminal.** Press **Ctrl**, **Alt** and **T** together. If nothing happens, open your application menu, type **Terminal** and click it.
2. **Go to your Downloads folder.** Copy this line, paste it in the terminal (right-click → **Paste**, or **Ctrl + Shift + V**) and press **Enter**:
   ```
   cd "$(xdg-user-dir DOWNLOAD)"
   ```
3. **Install the file.** Copy the line for your system, paste it and press **Enter**:
   - Debian, Ubuntu, Linux Mint and similar:
     ```
     sudo apt install ./job-hunter_1.2.0_all.deb
     ```
   - Arch, Manjaro, EndeavourOS, Omarchy and similar:
     ```
     sudo pacman -U job-hunter-1.2.0-1-any.pkg.tar.zst
     ```
4. **Type your computer password** and press **Enter**. Nothing appears on the screen while you type: that is normal.
5. If it asks **"Do you want to continue? [Y/n]"**, type **Y** and press **Enter**.
6. When the terminal shows the line where you can type again, it is installed. You can close the terminal.

To open Job Hunter: open your application menu, type **Job Hunter** and click it.

> [!NOTE]
> **The first time it opens it can take 2 or 3 minutes** and needs internet: it finishes installing what it needs. The next times it opens in seconds.

---

## Step 3. Choose your AI

When Job Hunter opens, you see **Getting started**, with four steps. In step **1. Which AI to use**, click the AI you have an account for.

### If you chose Claude Code or Codex

Job Hunter shows two commands with a **Copy** button: one to install the AI and one to sign in.

1. **Open a terminal:**
   - Windows: press the **Windows** key, type **Terminal** (or **PowerShell**) and press **Enter**.
   - Linux: press **Ctrl + Alt + T**.
2. In Job Hunter, click **Copy** next to the **first** command.
3. In the terminal, paste it (Windows: right-click; Linux: **Ctrl + Shift + V**) and press **Enter**. Wait until it finishes. On Windows, if it asks to accept terms, type **Y** and press **Enter**.
4. Do the same with the **second** command (the one that ends in `login`). A web page opens: sign in with your Claude or ChatGPT account and click **Authorize**.
5. **Close Job Hunter and open it again.** It must restart to detect the AI you just installed.
   - Windows: press the **Windows** key, type **Close Job Hunter** and press **Enter**. Then open Job Hunter again.
   - Linux: in your application menu, click **Close Job Hunter**. Then open Job Hunter again.
6. In **Getting started**, click **Check again**. When it says that it is ready, this step is done.

> [!NOTE]
> **Codex on Linux** needs Node.js first. Install it with `sudo apt install nodejs npm` (Debian, Ubuntu) or `sudo pacman -S nodejs npm` (Arch), then run the Codex commands.

### If you chose External AI via API

Click **Settings**, find **External AI**, and fill in the address, the model and the key that your AI service gives you. Click **Save and check**.

---

## Step 4. Add your CV

In step **2. Your background**, click **Add a CV or profile** and choose one of these:

- **Upload your CV as a PDF.** The AI can also turn it into a professional profile, which gives better results.
- **Answer some questions** so the AI writes your profile.

You can add several CVs. The more detail your CV or profile has (dates, tools, results), the better.

## Step 5. Say what job you are looking for

In the panel on the left:

1. In **Job titles**, type a job title (for example, `Key Account Manager`) and press **Enter**. You can add several.
2. In **Locations**, type a country or city and press **Enter**.
3. Click **Save**.

## Step 6. Connect Chrome (only to apply)

Skip this step if you only want to search. Only Claude Code can apply.

1. Open **Google Chrome**.
2. Go to **https://claude.ai/chrome** and click **Add to Chrome**, then **Add extension**.
3. Click the Claude icon in Chrome's toolbar (top right; if you do not see it, click the puzzle piece icon) and sign in with **the same Claude account** you used in step 3.
4. In the same Chrome, sign in to **LinkedIn** and to the other job portals where you want to apply.
5. In Job Hunter's **Getting started**, step **4. Chrome to apply to jobs**, click **Check the connection**. If a question appears in Chrome, click **Connect**.

## Step 7. Search

Click **Search for jobs**, at the bottom left. A search takes several minutes. Tick **Notify me when the search finishes** if you want to do something else meanwhile.

Click **Guide**, next to the language button at the top, for a tour of the screen.

---

## Everyday use

| To | Do this |
|---|---|
| Open Job Hunter | Windows key or application menu → **Job Hunter** |
| Close it | Close its window. If it is working, it closes when it finishes |
| Change the language | Click the flag at the top left |
| See the tour again | Click **Guide** |

## Update to a new version

Download the new file (step 1) and install it the same way (step 2), over the old version. Your data is kept.

## Uninstall

- **Windows:** **Settings** → **Apps** → **Installed apps** → **Job Hunter** → the three dots → **Uninstall**.
- **Debian, Ubuntu:** in a terminal, `sudo apt remove job-hunter`.
- **Arch:** in a terminal, `sudo pacman -R job-hunter`.

Your profile, CVs and applications are not deleted. They stay in this folder, in case you install it again:

| System | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\JobHunter` (paste it in the File Explorer address bar) |
| Linux | `~/.local/share/job-hunter` |

## Something does not work

| Problem | Solution |
|---|---|
| "Windows protected your PC" | Click **More info**, then **Run anyway** |
| Job Hunter opens as a browser tab, not in its own window | Install Google Chrome. On Linux, Chromium or Brave also work |
| It does not detect the AI you installed | Close Job Hunter with **Close Job Hunter** and open it again |
| The first launch on Linux takes long | Wait 2 or 3 minutes with internet on. It only happens once |
| A search finds nothing | Add more job titles or locations, or lower the minimum match |
| An application says **Needs your attention** | Read the reason. Complete it yourself in Chrome and click **I have sent it**, or skip it |
| Anything else | Ask the person who shared Job Hunter with you, and tell them what the screen says |
