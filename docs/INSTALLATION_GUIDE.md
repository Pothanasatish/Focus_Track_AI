# FocusTrack AI – Installation & Setup Guide

Follow these step-by-step instructions to set up and run **FocusTrack AI** from scratch on Windows 10/11.

## Prerequisites
- **Operating System**: Windows 10 or Windows 11
- **Python**: Python 3.11 or newer installed
- **Internet Connection**: Required for `pip install` and optional Groq AI reports

---

## Step 1: Open the Project Folder
Open PowerShell and navigate to the project directory:
```powershell
cd "c:\Users\jonna\OneDrive\Documents\Infosys-milestone 1"
```

## Step 2: Create a Virtual Environment
```powershell
python -m venv venv
```
*(If `python` points to a disabled Windows Store alias, use the full path to your Python executable, e.g., `C:\Users\<YourName>\AppData\Local\Python\pythoncore-3.15-64\python.exe -m venv venv`.)*

## Step 3: Activate the Virtual Environment
```powershell
venv\Scripts\activate
```
You should see `(venv)` at the beginning of your PowerShell prompt.

## Step 4: Install Required Packages
```powershell
pip install -r requirements.txt
```

## Step 5: Configure Environment Variables (Groq AI)
1. Copy the example environment file:
   ```powershell
   copy .env.example .env
   ```
2. Open `.env` in a text editor and replace `your_api_key_here` with your Groq API key from [https://console.groq.com/keys](https://console.groq.com/keys).
3. Save the file. Never commit `.env` to Git (it is already listed in `.gitignore`).

## Step 6: Run Automated Tests
Verify all 28 unit and integration tests pass:
```powershell
pytest -v
```

## Step 7: Launch the Dashboard
```powershell
streamlit run app.py
```
Your default web browser will open `http://localhost:8501`.
- Monitoring starts **Stopped** by default.
- Click **▶ Start** in the sidebar to begin tracking.
- Click **❚❚ Pause** or **■ Stop** at any time.

## Step 8: Optional CLI Mode
To run monitoring in the terminal without the web dashboard:
```powershell
python main.py
```
Press `Ctrl+C` to stop cleanly and view today's summary.
