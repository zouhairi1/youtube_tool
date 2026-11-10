# Nerd Uncovered tool: how to install it (Windows)

You only do steps 1 to 3 **once**. After that, you only do step 4.

## 1. Download
1. Open https://github.com/zouhairi1/youtube_tool
2. Click the green **Code** button, then **Download ZIP**.
3. Right-click the ZIP, choose **Extract All**, and put the folder on your Desktop.

## 2. Install (10 to 15 minutes)
1. Open the folder and **double-click `setup.bat`**.
   - If Windows shows "Windows protected your PC", click **More info**, then **Run anyway**.
2. Keep the black window open. It installs everything by itself.
3. When it asks for a **Gemini key**:
   - Open https://aistudio.google.com/apikey and sign in with your Google account.
   - Click **Create API key**, copy it, paste it in the black window (right-click pastes), then press **Enter**.
4. When it asks **Install Claude Code now? (y/n)**:
   - Type **y** if you have a Claude Pro account (it writes the best scripts). Follow the steps to sign in, then type `/exit`.
   - Type **n** if you don't. Gemini will write the scripts instead (slower).
5. Wait until it says **DONE**.

## 3. First run (once, long)
1. Double-click **`start_app.bat`**. A black window opens (keep it open) and the app opens in your browser.
2. Go to **Today** and click **Refresh channels**. The first time it reads all the channels, so it takes **1 hour or more**.
   Keep the laptop on. You can stop it (close the black window) and click it again later: it continues where it stopped.

## 4. Every day
1. Double-click **`start_app.bat`**.
2. **Today → Write scripts**, then read them in **Scripts**, and click **Approve** or **Reject**.

## If something goes wrong
| Problem | Fix |
|---|---|
| setup.bat says Python could not be installed | Install Python 3.11 from https://www.python.org/downloads/ (check **Add python.exe to PATH**), then run `setup.bat` again |
| The page doesn't open | Is the black window still open? Double-click `start_app.bat` again, or open http://localhost:8501 |
| Wrong Gemini key | Open the file `.env` in the folder with Notepad and fix the key |
| Anything else | Send a screenshot of the black window to your friend |
