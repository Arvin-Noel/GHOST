# Email Setup — DHI ERP

## Step 1 — Get a Gmail App Password

1. Log into your Gmail account
2. Go to → https://myaccount.google.com/apppasswords
3. Click **Create app password**
4. Name it something like `DHI ERP`
5. Copy the 16-character password shown (e.g. `abcd efgh ijkl mnop`)

> **If you don't see App Passwords**, you need to enable 2-Step Verification first:
> https://myaccount.google.com/security → "2-Step Verification" → Turn on

---

## Step 2 — Set Environment Variables

Open a new terminal in the `d:\GHOST` folder and paste:

```powershell
$env:SMTP_USER = "yourgmail@gmail.com"
$env:SMTP_PASS = "abcdefghijklmnop"   # your 16-char App Password (no spaces)
python app.py
```

Replace `yourgmail@gmail.com` with your actual Gmail and the password with the one you copied.

---

## How it works

- When a student registers with their campus code, a USN is **auto-generated**
- A **real email** is sent to the student's Gmail containing their USN
- The student uses their **USN** to log in at `/student/`
- No admin approval needed

---

## No Gmail? (Test Mode)

If the env vars are not set, emails are **not sent**. Instead they're written to:

```
d:\GHOST\email_log.txt
```

You can open that file to see what would have been emailed.
