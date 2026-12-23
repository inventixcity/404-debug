<div align="center">

```
    __ __   ____  __ __      __     __
   / // /  / __ \/ // /     / /__  / /  __ ___  ___ _
  / // /_ / / / / // /_    / / _ \/ _ \/ // / |/ _ `/
 /__  __// /_/ /__  __/   /_/\___/_.__/\_,_/|_/\_, /
   /_/   \____/  /_/                           /___/
```

**AI-powered error explainer for student developers**

*Developed by Umer @ Inventix · 404 Squad — ACM CUI Lahore*

---

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Providers](https://img.shields.io/badge/AI-Groq%20%7C%20Gemini%20%7C%20DeepSeek%20%7C%20OpenAI%20%7C%20Anthropic-purple.svg)](#-supported-ai-providers)

</div>

---

## What is 404-debug?

`404-debug` is a cross-platform command-line tool that **wraps your normal development commands** and uses AI to explain errors when they occur. Instead of copy-pasting a stack trace into ChatGPT, just prefix your command with `f404` and get an instant, context-aware explanation in your terminal.

```bash
# Without 404-debug (you're on your own)
$ python script.py
NameError: name 'result' is not defined

# With 404-debug (AI explains right there)
$ f404 python script.py
NameError: name 'result' is not defined

  ?? Concept Mode
  ┌──────────────────────────────────────────────────┐
  │ `result` doesn't exist in scope at line 5.       │
  │ You referenced it before assigning it a value.   │
  │                                                  │
  │ Where should `result` first get a value in       │
  │ your program's flow?                             │
  └──────────────────────────────────────────────────┘
```

It also builds a **persistent project error graph** — a log of every error your project has ever produced, which errors are fixed, which keep recurring, and how they relate to each other. You can send this entire history to the AI for a deep, pattern-aware analysis.

> **Why `f404` and not `404`?** PowerShell treats `404` as a number literal and refuses to run it as a command. The `f` prefix makes it a valid identifier in every shell — CMD, PowerShell, bash, and zsh.

---

## Table of Contents

1. [Supported Languages](#-supported-languages)
2. [Supported AI Providers](#-supported-ai-providers)
3. [Prerequisites](#-prerequisites)
4. [Installation](#-installation)
   - [Method 1: Pre-built Folder — No Python Needed (Recommended for sharing)](#method-1-pre-built-folder--no-python-needed-recommended-for-sharing)
   - [Method 2: pipx](#method-2-pipx)
   - [Method 3: pip](#method-3-pip)
   - [Method 4: From Source](#method-4-from-source-developers)
5. [Making `f404` Available Everywhere (PATH Setup)](#-making-f404-available-everywhere-path-setup)
   - [Windows](#windows)
   - [macOS](#macos)
   - [Linux](#linux)
6. [First-Time Setup](#-first-time-setup)
7. [Updating Your API Key](#-updating-your-api-key)
8. [Getting Your API Key](#-getting-your-api-key)
   - [Groq (Free — Start Here)](#groq-free--start-here-)
   - [Google Gemini](#google-gemini)
   - [DeepSeek](#deepseek)
   - [OpenAI](#openai)
   - [Anthropic (Claude)](#anthropic-claude)
9. [Usage Guide](#-usage-guide)
   - [Running Commands](#running-commands)
   - [AI Explanation Modes](#ai-explanation-modes)
   - [The Project Error Graph](#the-project-error-graph)
   - [All Commands Reference](#all-commands-reference)
10. [Real-World Examples](#-real-world-examples)
11. [Cost Guide](#-cost-guide)
12. [Configuration Reference](#-configuration-reference)
13. [Troubleshooting](#-troubleshooting)
14. [FAQ](#-faq)

---

## 🌐 Supported Languages

The error parser automatically detects the language from your command and stderr output. Program names are matched as whole words, so `./success` is not mistaken for `cc`:

| Language | Detection | Error types detected |
|---|---|---|
| **Python** | `python`, `python3`, `Traceback` in stderr | NameError, TypeError, SyntaxError, ImportError, and all built-in exceptions |
| **Go** | `go build`, `go run`, `go test`, `go install`, or a `# package` header in stderr | Compiler errors with the `.go` file and line |
| **C / C++** | `gcc`, `g++`, `clang`, `cc` | Compile errors, linker errors (undefined reference) |
| **Java** | `javac`, `java` | Compile errors, runtime exceptions |
| **Rust** | `cargo`, `rustc` | Compiler errors with error codes (E0xxx) |
| **JavaScript / Node** | `node`, `npm`, `npx`, `pnpm`, `yarn`, `deno`, `bun` | TypeError, ReferenceError, SyntaxError |
| **Make** | `make` | Build system failures |
| **Any program** | Exit code ≠ 0 | Generic fallback — captures last line of stderr |

---

## 🤖 Supported AI Providers

| Provider | Best For | Free Tier | Quality |
|---|---|---|---|
| **Groq** ⭐ | Students, beginners — start here | Yes (generous) | Excellent |
| **Google Gemini** | Daily use after free-tier runs out | Limited | Excellent |
| **DeepSeek** | Cheapest paid option | No | Excellent for code |
| **OpenAI** | Most familiar to students | No | Very good |
| **Anthropic** | Best explanations | No | Best |

---

## 📋 Prerequisites

| Requirement | Version | How to check |
|---|---|---|
| Python | 3.9 or newer | `python --version` |
| pip | Any recent version | `pip --version` |
| pipx (recommended) | Any | `pipx --version` |
| Internet connection | — | Required for AI API calls |

### Install Python

- **Windows / macOS**: Download from [python.org](https://www.python.org/downloads/). During installation, **check "Add Python to PATH"**.
- **Linux (Ubuntu/Debian)**: `sudo apt install python3 python3-pip`
- **Linux (Fedora)**: `sudo dnf install python3 python3-pip`

### Install pipx

```bash
# Windows (PowerShell)
python -m pip install --user pipx
python -m pipx ensurepath

# macOS
brew install pipx
pipx ensurepath

# Linux
python3 -m pip install --user pipx
python3 -m pipx ensurepath
```

> **Restart your terminal after running `pipx ensurepath`** so the PATH change takes effect.

---

## 📦 Installation

### Method 1: Pre-built Folder — No Python Needed (Recommended for sharing)

This is the **easiest method for sharing with other students**. The distributed zip contains a pre-extracted folder with `f404.exe` and all its dependencies. The recipient needs nothing pre-installed — no Python, no pip, nothing.

> **Why a folder and not a single .exe?** Distributing as a folder means the tool starts in under 0.5 seconds. A single bundled `.exe` has to extract ~55 MB to a temp directory on every launch, which takes 10–15 seconds. The folder avoids that entirely.

#### For the person receiving the file

1. Download `f404-win64.zip` (shared via WhatsApp, Google Drive, USB drive, etc.)
2. Extract it — you'll get a folder called `f404\` containing `f404.exe` and a `_internal\` folder
3. Move the entire `f404\` folder somewhere permanent — for example:
   - `C:\Tools\f404\`
   - `C:\Users\YourName\bin\f404\`
4. Add that folder to your PATH — see [PATH Setup → Windows](#windows) below
5. Open a **new** terminal and run:
   ```cmd
   f404 --version
   ```
6. Run the setup wizard:
   ```cmd
   f404 config init
   ```

> **Important:** Keep `f404.exe` and the `_internal\` folder together in the same directory. Do not move the `.exe` out of the folder — it won't work without `_internal\` next to it.

#### Quick install script for recipients (PowerShell — run once)

Copy-paste this into **PowerShell**. Update the source path to wherever you saved the zip:

```powershell
# Step 1 — Extract the zip
$zipPath = "$env:USERPROFILE\Downloads\f404-win64.zip"   # change if needed
$destDir = "C:\Tools"
New-Item -ItemType Directory -Force -Path $destDir | Out-Null
Expand-Archive -Path $zipPath -DestinationPath $destDir -Force

# Step 2 — Add C:\Tools\f404 to your user PATH permanently
$toolPath = "C:\Tools\f404"
$current  = [Environment]::GetEnvironmentVariable("PATH", "User")
if ($current -notlike "*$toolPath*") {
    [Environment]::SetEnvironmentVariable("PATH", "$toolPath;$current", "User")
    Write-Host "PATH updated." -ForegroundColor Green
} else {
    Write-Host "$toolPath already in PATH." -ForegroundColor Cyan
}

Write-Host "Done! Close this window, open a new terminal, and run: f404 --version"
```

#### Notes on the distributed build

| Property | Value |
|---|---|
| Distribution format | Zip containing `f404\` folder |
| Extracted size | ~120 MB |
| Python required | No |
| Runs on | Windows 10 / 11 (64-bit) |
| Startup time | ~0.5 sec |
| Antivirus | May flag it as unknown (it's not signed). Click "Run anyway" or "Allow". |
| Internet | Required for AI API calls |

> **Why does antivirus flag it?** PyInstaller bundles Python inside the folder. Windows Defender and other AV tools sometimes flag unsigned executables that contain a bundled Python environment. This is a false positive. The source code is fully open and available. If your institution's AV blocks it, use the `pipx` method instead.

---

### Method 2: pipx

`pipx` installs CLI tools in isolated environments and **automatically adds them to your PATH**. Requires Python.

```bash
pipx install 404-debug
```

Verify:
```bash
f404 --version
```

To upgrade later:
```bash
pipx upgrade 404-debug
```

---

### Method 3: pip

```bash
pip install 404-debug
```

> With `pip`, the `f404` command is placed in your Python's **Scripts directory**. You may need to add this to PATH manually — see [Making `f404` Available Everywhere](#-making-f404-available-everywhere-path-setup).

Verify:
```bash
f404 --version
```

---

### Method 4: From Source (Developers)

```bash
git clone https://github.com/umerfraz2005/404-debug.git
cd 404-debug
pip install -e ".[dev]"
f404 --version
pytest   # run test suite
```

---

## 🗺 Making `f404` Available Everywhere (PATH Setup)

After installation, the `f404` command must be on your system's PATH so you can run it from any directory in any terminal window.

### Windows

#### Check if it's already working

Open a new **Command Prompt** or **PowerShell** and type:
```cmd
f404 --version
```
If it shows the version — you're done. If you get `'f404' is not recognized`, follow the steps below.

#### For the pre-built folder (Method 1)

Add the `f404\` folder itself to PATH — not its parent:

```powershell
# In PowerShell — replace with your actual path
$toolPath = "C:\Tools\f404"
$current  = [Environment]::GetEnvironmentVariable("PATH", "User")
if ($current -notlike "*$toolPath*") {
    [Environment]::SetEnvironmentVariable("PATH", "$toolPath;$current", "User")
    Write-Host "Done. Close and reopen this terminal."
} else {
    Write-Host "Already in PATH."
}
```

#### For pipx / pip installs

```powershell
# Run this in PowerShell to fix it permanently:
$p   = python -c "import sysconfig; print(sysconfig.get_path('scripts'))"
$cur = [Environment]::GetEnvironmentVariable("PATH","User")
[Environment]::SetEnvironmentVariable("PATH","$cur;$p","User")
Write-Host "Done. Close and reopen this terminal."
```

> **With `pipx`**: Run `pipx ensurepath` — it handles all of this automatically.

---

### macOS

```bash
f404 --version
```

If you used `pipx`, it should already work after running `pipx ensurepath`.  
If you used `pip`, find the scripts directory:
```bash
python3 -c "import sysconfig; print(sysconfig.get_path('scripts'))"
```

Add it to your shell profile:
```bash
# For zsh (default on modern macOS — edit ~/.zshrc)
echo 'export PATH="$HOME/Library/Python/3.x/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc

# For bash (edit ~/.bash_profile or ~/.bashrc)
echo 'export PATH="$HOME/Library/Python/3.x/bin:$PATH"' >> ~/.bash_profile
source ~/.bash_profile
```
> Replace `3.x` with your actual Python version (e.g., `3.12`).

---

### Linux

```bash
f404 --version
```

If using `pip install --user`:
```bash
# Add ~/.local/bin to PATH (where pip --user scripts live)
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc
```

---

## 🚀 First-Time Setup

Run the interactive setup wizard once after installation:

```bash
f404 config init
```

You will be guided through **4 steps**:

```
Step 1 of 4 — Choose your AI provider

  #   Provider              Badge        Note
  1   Groq                  FREE         Completely free with generous rate limits
  2   Gemini                FREE TIER    $0.15/1M input after free tier
  3   Deepseek              $0.14/1M     extremely affordable
  4   Openai                $0.15/1M     $0.15/1M input
  5   Anthropic             $0.25/1M     $0.25/1M input

  Enter number [1–5] (default: 1): _

Step 2 of 4 — Choose a model
  ...

Step 3 of 4 — Enter your API key
  Free key (no card needed) → https://console.groq.com/keys
  API Key: [hidden input]

Step 4 of 4 — Choose your default explanation mode
  1. concept — mentor mode: explains WHY, no code fix
  2. guide   — step-by-step fix with corrected code
  3. deep    — full project history context
```

Your configuration is saved to:
- **Windows**: `%APPDATA%\404-debug\config.json`
- **macOS**: `~/Library/Application Support/404-debug/config.json`
- **Linux**: `~/.config/404-debug/config.json`

The API key is stored in plain text in this file. Do not commit it to version control.

---

## 🔄 Updating Your API Key

**Already ran `f404 config init` but need to change your API key, switch providers, or pick a different model?**

Run:

```bash
f404 config update
```

This re-runs the same interactive wizard and **overwrites** the existing config. Use it whenever you:

- Got a new API key (e.g., rotated it for security, or the old one expired)
- Switched from Groq to Gemini (or any other provider)
- Want to change the default explanation mode
- See `AuthenticationError` when running a command — your key is likely wrong or expired

You can also check what's currently configured (key is partially hidden):

```bash
f404 config show
```

Or edit the config file directly in a text editor:

```cmd
# Windows
notepad %APPDATA%\404-debug\config.json

# macOS / Linux
nano ~/.config/404-debug/config.json
```

---

## 🔑 Getting Your API Key

### Groq (Free — Start Here ⭐)

Groq is **completely free** with a generous rate limit. No credit card required. Perfect for students.

**Recommended model:** `llama-3.3-70b-versatile`

**Step-by-step:**

1. Go to **[console.groq.com](https://console.groq.com)**
2. Click **"Sign Up"** — you can use Google or GitHub for instant login
3. After signing in, click **"API Keys"** in the left sidebar
4. Click **"Create API Key"**
5. Give it a name (e.g., `404-debug`) and click **"Submit"**
6. **Copy the key immediately** — it starts with `gsk_` and is only shown once
7. Paste it when `f404 config init` (or `f404 config update`) asks for your API key

**Free tier limits (as of 2025):**
- 14,400 requests/day on most models
- 6,000 tokens/minute
- More than enough for daily student use

---

### Google Gemini

**Recommended model:** `gemini-2.5-flash` (fastest, cheapest)

**Step-by-step:**

1. Go to **[aistudio.google.com](https://aistudio.google.com)**
2. Sign in with your Google account
3. Click **"Get API key"** in the left sidebar → **"Create API key"**
4. Choose **"Create API key in new project"** (or select an existing project)
5. Copy the key — it starts with `AIza`
6. Paste it into `f404 config init` or `f404 config update`

**Free tier:** Available with rate limits. Check [ai.google.dev/gemini-api/docs/pricing](https://ai.google.dev/gemini-api/docs/pricing) for current limits.

**After the free tier:** Billing is required. Add a credit card at [console.cloud.google.com/billing](https://console.cloud.google.com/billing). Typical cost: **$0.15 per 1M input tokens** — a few cents per session.

---

### DeepSeek

**Recommended model:** `deepseek-chat` (DeepSeek V3 — excellent coding quality)

**Step-by-step:**

1. Go to **[platform.deepseek.com](https://platform.deepseek.com)**
2. Click **"Sign Up"**
3. After signing in, go to **"API Keys"** in the left menu
4. Click **"Create new secret key"**
5. Copy the key — it starts with `sk-`
6. Add credits: go to **"Top Up"** and add a minimum amount (usually $5)
7. Paste the key into `f404 config init` or `f404 config update`

**Cost:** ~$0.14 per 1M input tokens, $0.28 per 1M output tokens.  
A typical `f404` call uses ~1,000–3,000 tokens — roughly **$0.0004–$0.001 per call**. You can run thousands of queries on $1.

---

### OpenAI

**Recommended model:** `gpt-4o-mini` (best balance of quality and price)

**Step-by-step:**

1. Go to **[platform.openai.com](https://platform.openai.com)**
2. Sign up or log in
3. Click your profile icon (top-right) → **"API keys"** → **"Create new secret key"**
4. Give it a name and click **"Create secret key"**
5. Copy the key — it starts with `sk-` and is only shown once
6. Add credits: go to **[platform.openai.com/settings/billing](https://platform.openai.com/settings/billing)** and add $5–$10
7. Paste the key into `f404 config init` or `f404 config update`

**Cost:** $0.15 per 1M input tokens, $0.60 per 1M output tokens.

> **Note:** OpenAI does not offer a meaningful free tier for API access as of 2025. New accounts may receive $5 in free credits.

---

### Anthropic (Claude)

**Recommended model:** `claude-3-haiku-20240307` (fastest and cheapest Claude)

**Step-by-step:**

1. Go to **[console.anthropic.com](https://console.anthropic.com)**
2. Sign up for an account
3. Go to **"Settings"** → **"API Keys"** → **"Create Key"**
4. Copy the key — it starts with `sk-ant-`
5. Add credits: **"Settings"** → **"Billing"** → **"Add Credits"**
6. Paste the key into `f404 config init` or `f404 config update`

**Cost:** $0.25 per 1M input tokens, $1.25 per 1M output tokens.

> **Which Claude model is best for 404-debug?** `claude-3-haiku` is fastest and cheapest. Choose `claude-3-5-sonnet` if you want the highest-quality explanations and don't mind the higher cost.

---

## 📖 Usage Guide

### Running Commands

Prefix any command with `f404`. The `run` subcommand is optional — you can write it either way:

```bash
# Short form (run is implied)
f404 python script.py
f404 g++ main.cpp -o out

# Explicit form (also fine)
f404 run python script.py
f404 run g++ main.cpp -o out
```

```bash
# Python
f404 python script.py
f404 python -m pytest
f404 python manage.py migrate

# C / C++
f404 gcc hello.c -o hello
f404 g++ main.cpp -o out

# Java
f404 javac Main.java
f404 java Main

# Node.js / JavaScript
f404 node app.js
f404 npm start
f404 npx ts-node index.ts

# Rust
f404 cargo build
f404 cargo run

# Go
f404 go build ./...
f404 go test ./...

# Make / build systems
f404 make
f404 make build

# Compound commands (MUST be quoted)
f404 "g++ main.cpp -o out && ./out"
f404 "make build && make test"
f404 "pip install -r requirements.txt && python app.py"
```

> **Important:** If your command contains `&&`, `||`, `;`, or pipes (`|`), wrap the **entire command in double quotes**. Otherwise your shell evaluates the operators before `f404` sees them.

**What happens on success:**
```bash
$ f404 python script.py
─────────────────────────────────
  $ python script.py  <- running via 404-debug
─────────────────────────────────

Hello, World!

─────────────────────────────────
✔  EXIT 0  Command finished cleanly.
```

**What happens on failure:**
```bash
$ f404 python script.py
─────────────────────────────────
  $ python script.py  <- running via 404-debug
─────────────────────────────────

Traceback (most recent call last):
  File "script.py", line 5, in <module>
    print(name)
NameError: name 'name' is not defined

─────────────────────────────────
✖  EXIT 1  Sending to AI...
─────────────────────────────────

  ?? Concept Mode — Understanding the Error
  ╔══════════════════════════════════════════╗
  ║ `name` doesn't exist in scope here.     ║
  ║ You used it before assigning it.        ║
  ╚══════════════════════════════════════════╝

  [#] Project graph:  1 open  0 fixed  0 recurring  (1 total errors logged)
```

---

### AI Explanation Modes

Pass `--mode` (or `-m`) to choose how the AI responds:

#### `concept` (Default) — The Mentor

The AI explains **why** the error happens without writing the fix. Best for learning. Forces you to think.

```bash
f404 python script.py
f404 --mode concept python script.py   # same as above
```

---

#### `guide` — The Direct Fix

The AI gives a numbered, step-by-step fix with corrected code. Best when you need to move fast.

```bash
f404 --mode guide python script.py
f404 -m guide g++ main.cpp
```

---

#### `deep` — Full Project Context

The AI receives your **entire project error history** alongside the current error. It identifies patterns, recurring mistakes, and gives a holistic analysis. Best for debugging stubborn or related issues.

```bash
f404 --deep python script.py
f404 --mode deep python script.py   # same thing
```

---

#### Skip AI entirely

```bash
f404 --silent python script.py
f404 -s python script.py
```

Runs the command normally and exits. Exit code is preserved. This works before `f404 config init`, since no AI provider is needed.

---

#### Machine-readable output

```bash
f404 run --json python script.py
```

Prints exactly one JSON object on stdout and streams the command's own stdout and stderr to stderr, so a script can parse stdout directly. The exit code is the command's. The diagnostic comes from the local parser, so no configuration or AI call is needed, and nothing is written to the error graph:

```json
{"version": 1, "command": "python script.py", "exit_code": 1,
 "diagnostic": {"error_type": "KeyError", "language": "python", "file": "script.py",
                "line": 3, "summary": "KeyError: 'k'", "fingerprint": "f817ee421f"}}
```

`diagnostic` is `null` when the command succeeds or fails without writing to stderr. `--json` cannot be combined with `--mode` or `--deep`.

---

#### Repeated failures reuse their explanation

When the same command fails again with exactly the same stderr, in the same mode and with the same provider and model, `f404` shows the explanation it saved last time instead of asking the AI again. The failure is still recorded in the error graph. Any change to the error output, the mode, the provider or the model asks afresh, and `--deep` always asks because its answer depends on the project history.

Saved explanations live next to the graph in `.404debug/explanations.json`; only the 200 most recent are kept. Deleting the file is safe and simply clears them.

---

### The Project Error Graph

Every time a command fails, `f404` logs the error to a graph file:
```
<your-project-directory>/.404debug/error_graph.json
```

This file is **per-project** — it lives alongside your code and tracks that project's error history.

#### View open errors

```bash
# Show only open (unresolved) errors
f404 graph show

# Show all errors including fixed ones
f404 graph show --all
f404 graph show -a
```

#### Deep analysis of all open errors

```bash
f404 graph analyze
```

Sends the full graph to the AI — all errors, their states, and full stderr of recent failures. You get one comprehensive analysis covering all outstanding issues and their relationships.

#### Mark an error as fixed

```bash
# Get the ID from `f404 graph show`
f404 graph mark-fixed 3f9ab
```

Errors are also **automatically marked fixed** when you re-run the same command and it exits successfully.

#### Clear the graph

```bash
f404 graph clear            # prompts for confirmation
f404 graph clear --force    # skips confirmation
```

#### Understanding graph states

| State | Meaning |
|---|---|
| `open` | Error occurred, not yet resolved |
| `fixed` | Same command later exited 0, or manually marked fixed |
| `recurring` | Exact same error (same type + file + line) occurred again after being open |

---

### All Commands Reference

```
f404 --version / -v          Print version and attribution, exit.
f404 --help                  Show help for any command.
f404 info                    Show tool info panel.

f404 [run] <command>         Wrap and run a command. 'run' is optional.
  --mode / -m  concept       (default) AI explains WHY — no code fix
               guide         AI gives step-by-step fix with code
               deep          AI gets full project error history
  --deep / -d                Shorthand for --mode deep
  --silent / -s              Run without AI analysis
  --json                     (run only) Print one JSON result, no AI

f404 config init             First-time setup wizard.
f404 config update           Change provider, model, API key, or mode.
f404 config show             Show current config (key redacted).

f404 graph show              Show open errors table.
  --all / -a                 Include fixed errors.
f404 graph analyze           Send full graph to AI for deep analysis.
f404 graph mark-fixed <id>   Manually mark error <id> as fixed.
f404 graph clear             Delete the project graph file.
  --force / -f               Skip confirmation.
```

---

## 💡 Real-World Examples

### Example 1: Python beginner debugging a NameError

```bash
$ cat script.py
total = 0
for i in range(10):
    total += i
print(avearge)   # typo!

$ f404 python script.py
NameError: name 'avearge' is not defined

?? Concept Mode
'avearge' doesn't exist. Python is case-sensitive and typo-sensitive —
it won't guess that you meant 'average' or 'total'.

Check every place you used this name. Is it spelled consistently?
```

### Example 2: C++ compilation error with guide mode

```bash
$ f404 --mode guide g++ main.cpp -o out
main.cpp:7:5: error: expected ';' before 'return'

>> Guide Mode
Missing semicolon after the expression on line 6.

1. Open main.cpp, go to line 6
2. Add `;` at the end of the statement

Corrected:
\`\`\`cpp
int x = 5;   // <- semicolon was missing
return 0;
\`\`\`
```

### Example 3: Checking full project history after a bad debugging session

```bash
$ f404 graph show --all
# Shows 8 errors — 5 fixed, 3 open, 1 recurring

$ f404 graph analyze
** Deep Analysis
3 open TypeErrors all involve mixing string input with numeric operations —
calculator.py, converter.py, validator.py. Same root cause each time:
`input()` always returns a string but your functions assume an integer.

Fix all three by wrapping: `value = int(input("Enter number: "))`
```

### Example 4: Updating your API key when it expires

```bash
$ f404 python script.py
# AI call fails with AuthenticationError

$ f404 config update
# Re-run the wizard, paste your new API key at step 3
# Everything else (provider, model, mode) stays the same unless you change it
```

### Example 5: Compound command

```bash
$ f404 "gcc calculator.c -o calc && ./calc"
# If compilation fails, that error is captured and sent to AI.
# If compilation succeeds but ./calc crashes, that error is sent instead.
```

---

## 💰 Cost Guide

### How much does it actually cost?

A typical `f404` call sends ~1,500–3,000 input tokens and receives ~400–600 output tokens.

| Provider | Model | Input cost | Output cost | Cost per call | Calls per $1 |
|---|---|---|---|---|---|
| **Groq** | llama-3.3-70b | **$0** | **$0** | **$0** | **unlimited** |
| Gemini | gemini-2.5-flash | $0.15/1M | $0.60/1M | ~$0.001 | ~1,000 |
| DeepSeek | deepseek-chat | $0.14/1M | $0.28/1M | ~$0.0006 | ~1,600 |
| OpenAI | gpt-4o-mini | $0.15/1M | $0.60/1M | ~$0.001 | ~1,000 |
| Anthropic | claude-3-haiku | $0.25/1M | $1.25/1M | ~$0.002 | ~500 |

### Deep mode cost

Deep mode sends up to 10,000 input tokens (the full error graph). This roughly triples the input cost but is still very affordable on DeepSeek/Gemini (~$0.002 per deep analysis call).

### Recommendation for students

1. **Start with Groq** — it's completely free with no credit card
2. When you hit the free tier limit, switch to **Gemini 2.5 Flash** (free tier, then ~$0.001/call)
3. For the best coding-specific quality at minimum cost: **DeepSeek** ($5 lasts for thousands of calls)

---

## ⚙️ Configuration Reference

The config file is at:
- **Windows**: `%APPDATA%\404-debug\config.json`
- **macOS**: `~/Library/Application Support/404-debug/config.json`
- **Linux**: `~/.config/404-debug/config.json`

```json
{
  "provider": "groq",
  "model": "groq/llama-3.3-70b-versatile",
  "api_key": "gsk_xxxxxxxxxxxxxxxxxxxx",
  "mode": "concept"
}
```

| Field | Values | Description |
|---|---|---|
| `provider` | `groq`, `gemini`, `deepseek`, `openai`, `anthropic` | Which AI service to use |
| `model` | See provider tables | The specific model to call |
| `api_key` | String | Your API key for the chosen provider |
| `mode` | `concept`, `guide`, `deep` | Default explanation mode |

### Changing providers or updating your key

```bash
# Interactive wizard — recommended
f404 config update

# Or edit the file directly
notepad %APPDATA%\404-debug\config.json   # Windows
nano ~/.config/404-debug/config.json      # Linux/macOS
```

### Valid model strings

| Provider | Model string |
|---|---|
| Groq | `groq/llama-3.3-70b-versatile` |
| Groq | `groq/llama-3.1-8b-instant` |
| Groq | `groq/mixtral-8x7b-32768` |
| Gemini | `gemini/gemini-2.5-flash` |
| Gemini | `gemini/gemini-2.5-flash-lite` |
| Gemini | `gemini/gemini-2.5-pro` |
| DeepSeek | `deepseek/deepseek-chat` |
| DeepSeek | `deepseek/deepseek-coder` |
| OpenAI | `openai/gpt-4o-mini` |
| OpenAI | `openai/gpt-4o` |
| Anthropic | `anthropic/claude-3-haiku-20240307` |
| Anthropic | `anthropic/claude-3-5-sonnet-20241022` |

---

## 🔧 Troubleshooting

### `'f404' is not recognized as an internal or external command`

**Windows — most common issue.**

The `f404` folder is not in your PATH. Run this in PowerShell:

```powershell
$toolPath = "C:\Tools\f404"   # adjust if you installed elsewhere
$cur = [Environment]::GetEnvironmentVariable("PATH", "User")
[Environment]::SetEnvironmentVariable("PATH", "$toolPath;$cur", "User")
Write-Host "Done. Close and reopen this terminal."
```

Then close and reopen your terminal.

---

### `f404: command not found` (macOS / Linux)

```bash
# Find where it was installed
python3 -c "import sysconfig; print(sysconfig.get_path('scripts'))"

# Add to PATH
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && source ~/.bashrc
# or for zsh:
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
```

---

### `No configuration found, so this error cannot be explained.`

You haven't run the setup wizard yet. Commands still run and keep their exit code, and successful or `--silent` runs need no configuration; only the explanation of a failure does.

```bash
f404 config init
```

---

### `AI call failed: AuthenticationError`

Your API key is wrong or expired.

1. Go to your provider's dashboard and generate a new key
2. Run `f404 config update` and paste the new key at step 3

---

### `AI call failed: RateLimitError`

You've exceeded your provider's rate limit.

- **On Groq (free):** Wait a minute — the limit resets frequently
- **On other providers:** You may have exceeded your daily/monthly quota

Switch to a different provider:
```bash
f404 config update   # choose a different provider
```

---

### `AI call failed: litellm.exceptions.BadRequestError`

The model string in your config is invalid.

```bash
f404 config show   # check which model is configured
f404 config update # pick a valid model from the list
```

---

### The graph file is missing

The graph is created automatically on the first failed command in a project directory. Make sure you're running `f404` from inside your project folder.

```bash
cd /path/to/my-project
f404 python script.py
ls .404debug/
# → error_graph.json
```

---

### `f404.exe` crashes immediately / missing `_internal` error

You moved `f404.exe` out of the `f404\` folder. The exe must stay in the same directory as `_internal\`. Move the entire folder, not just the exe.

---

### Output is garbled / missing colours on Windows

Use **Windows Terminal** or **PowerShell** for the best experience. Both support full colour output. To install Windows Terminal: open Microsoft Store and search "Windows Terminal".

---

## ❓ FAQ

**Q: Does 404-debug send my source code to the AI?**

No. It only sends the **stderr output** (error message) from the failed command, the command itself, and the exit code. Your source files are never read or transmitted. In deep mode, it also sends the accumulated error history from the local `.404debug/error_graph.json` file.

---

**Q: Is my API key safe?**

The key is stored in your local config file with `chmod 600` permissions on Unix (owner-read-only). On Windows, it's in `%APPDATA%` which is protected by your user account's NTFS permissions. It is never logged, printed, or transmitted anywhere except the API provider you chose.

Do not commit the config file to version control.

---

**Q: Can I use 404-debug without an internet connection?**

No. The AI call requires an internet connection to reach the API provider. The `--silent` flag lets you use the tool without AI if you're offline.

---

**Q: Can I switch providers mid-project?**

Yes. Run `f404 config update` at any time. Your error graph is provider-independent.

---

**Q: Should I commit `.404debug/error_graph.json` to git?**

That's up to you. Committing it lets teammates and TAs see your full debugging history, which can be useful in a course setting. Add it to `.gitignore` if you want it to stay local.

---

**Q: Why is the `--deep` mode slower?**

It sends up to 10,000 characters of context (vs ~6,000 in normal mode), so it costs slightly more tokens and takes slightly longer (usually 2–5 extra seconds).

---

**Q: Can I use a custom/local model (Ollama, LM Studio)?**

Not yet in the standard build, but since the AI layer uses `litellm`, adding support is straightforward. Open an issue on GitHub and we'll add it.

---

## 🤝 Contributing

This project was built for the 404 Squad at ACM CUI Lahore. Contributions are welcome.

```bash
git clone https://github.com/umerfraz2005/404-debug.git
cd 404-debug
pip install -e ".[dev]"
pytest                          # run all tests
ruff check src/                 # lint
```

---

## 📄 License

MIT — see [LICENSE](LICENSE) for details.

---

<div align="center">

Built with love by **Umer @ Inventix** for the **404 Squad — ACM CUI Lahore**

*"The best way to learn to debug is to debug a lot — and understand why, not just how."*

</div>
