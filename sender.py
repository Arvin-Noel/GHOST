"""
sender.py — DHI ERP Email Sender
---------------------------------
Sends real emails via Gmail SMTP (or logs them if credentials are not set).

Set these environment variables before running app.py:
    SMTP_USER  — your Gmail address  (e.g. yourname@gmail.com)
    SMTP_PASS  — your Gmail App Password (NOT your login password)
               → https://myaccount.google.com/apppasswords

If the variables are not set, emails are written to email_log.txt instead.
"""

import os
import ssl
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# ── SMTP configuration ──────────────────────────────────────────────────────
SMTP_HOST  = os.environ.get('SMTP_HOST', 'smtp.gmail.com')
SMTP_PORT  = int(os.environ.get('SMTP_PORT', '587'))
SMTP_USER  = os.environ.get('SMTP_USER', '')   # set this to your Gmail
SMTP_PASS  = os.environ.get('SMTP_PASS', '')   # set this to your App Password
FROM_NAME  = os.environ.get('FROM_NAME', 'DHI ERP System')
FROM_EMAIL = os.environ.get('FROM_EMAIL', SMTP_USER or 'no-reply@dhi.edu')


def _log(to_email: str, subject: str, body_text: str, error: str = '') -> None:
    """Write a fallback entry to email_log.txt."""
    log_path = os.path.join(BASE_DIR, 'email_log.txt')
    sep = '=' * 60
    with open(log_path, 'a', encoding='utf-8') as f:
        if error:
            f.write(f"\n{sep}\nSMTP ERROR: {error}\n")
        else:
            f.write(f"\n{sep}\nMOCK EMAIL (no SMTP credentials set)\n")
        f.write(f"To      : {to_email}\nSubject : {subject}\n\n{body_text}\n{sep}\n")
    print(f"[email_log] → {to_email} | {subject}"
          + (f" | ERROR: {error}" if error else " (logged)"))


def send_email(subject: str, body_text: str, to_email: str,
               to_name: str = '', body_html: str = '') -> bool:
    """Send an email.  Falls back to email_log.txt if SMTP is not configured.

    Args:
        subject   : Email subject line
        body_text : Plain-text body (always required)
        to_email  : Recipient email address
        to_name   : Recipient display name (optional)
        body_html : HTML body (optional; shown if client supports it)

    Returns True if email was sent (or logged successfully).
    """
    recipient = f"{to_name} <{to_email}>" if to_name else to_email

    msg = MIMEMultipart('alternative')
    msg['Subject'] = subject
    msg['From']    = f"{FROM_NAME} <{FROM_EMAIL}>"
    msg['To']      = recipient

    msg.attach(MIMEText(body_text, 'plain', 'utf-8'))
    if body_html:
        msg.attach(MIMEText(body_html, 'html', 'utf-8'))

    if SMTP_USER and SMTP_PASS:
        try:
            context = ssl.create_default_context()
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(SMTP_USER, SMTP_PASS)
                server.sendmail(FROM_EMAIL, [to_email], msg.as_bytes())
            print(f"[email_sent] → {to_email} | {subject}")
            return True
        except Exception as e:
            _log(to_email, subject, body_text, error=str(e))
            return False

    # No credentials — mock send
    _log(to_email, subject, body_text)
    return True


# ── Pre-built email builders ─────────────────────────────────────────────────

def send_usn_email(name: str, email: str, usn: str) -> bool:
    """Send the student their auto-generated USN after registration."""
    subject   = "Your DHI ERP Student Account — USN Inside"

    body_text = f"""\
Hello {name},

Your student account has been created on the DHI ERP Portal.

  USN (University Seat Number): {usn}

Use your USN to log in at: http://localhost:5000/student/

Keep this safe — you will need it every time you log in.

Regards,
DHI ERP System
"""

    body_html = f"""\
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family:Segoe UI,Arial,sans-serif;background:#f1f5f9;margin:0;padding:0;">
  <table width="100%" cellpadding="0" cellspacing="0"
         style="background:#f1f5f9;padding:40px 0;">
    <tr><td align="center">
      <table width="520" cellpadding="0" cellspacing="0"
             style="background:#fff;border-radius:12px;overflow:hidden;
                    box-shadow:0 4px 24px rgba(0,0,0,.08);">
        <!-- Header -->
        <tr>
          <td style="background:#1e3a8a;padding:28px 36px;text-align:center;">
            <div style="width:48px;height:48px;background:#2563eb;border-radius:50%;
                        display:inline-flex;align-items:center;justify-content:center;
                        font-size:22px;font-weight:700;color:#fff;margin-bottom:12px;">S</div>
            <h1 style="margin:0;color:#fff;font-size:20px;font-weight:700;">DHI ERP Portal</h1>
            <p style="margin:4px 0 0;color:#93c5fd;font-size:13px;">Student Account Created</p>
          </td>
        </tr>
        <!-- Body -->
        <tr>
          <td style="padding:32px 36px;">
            <p style="margin:0 0 18px;color:#334155;font-size:15px;">
              Hello <strong>{name}</strong>,
            </p>
            <p style="margin:0 0 24px;color:#64748b;font-size:14px;line-height:1.6;">
              Your student account has been successfully created on the
              <strong>DHI ERP Portal</strong>. Use the USN below to sign in.
            </p>
            <!-- USN box -->
            <div style="background:#1e3a8a;border-radius:10px;padding:20px 28px;
                        text-align:center;margin:0 0 24px;">
              <p style="margin:0 0 6px;color:#93c5fd;font-size:11px;
                         letter-spacing:.1em;text-transform:uppercase;">
                Your USN (University Seat Number)
              </p>
              <p style="margin:0;color:#fff;font-size:28px;font-weight:700;
                         font-family:monospace;letter-spacing:.15em;">{usn}</p>
            </div>
            <p style="margin:0 0 8px;color:#64748b;font-size:13px;text-align:center;">
              Log in at &nbsp;
              <a href="http://localhost:5000/student/"
                 style="color:#2563eb;font-weight:600;text-decoration:none;">
                DHI ERP Student Portal
              </a>
            </p>
            <p style="margin:20px 0 0;color:#94a3b8;font-size:12px;text-align:center;">
              Keep this USN safe — you will need it every time you log in.
            </p>
          </td>
        </tr>
        <!-- Footer -->
        <tr>
          <td style="background:#f8fafc;padding:16px 36px;
                     border-top:1px solid #e2e8f0;text-align:center;">
            <p style="margin:0;color:#94a3b8;font-size:11px;">
              DHI ERP System &nbsp;·&nbsp; This is an automated message, please do not reply.
            </p>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>
"""
    return send_email(subject, body_text, email, to_name=name, body_html=body_html)
