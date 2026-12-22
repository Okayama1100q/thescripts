"""
Admin-only CLI script to provision a Teacher/Admin account in Supabase Auth + profiles.
Public self-registration as a teacher is intentionally disabled for security.

Usage:
  cd backend
  python scripts/create_teacher.py --email teacher@school.edu --password YourStrongPassword --name "Dr. Ananya Sharma"
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.supabase_client import get_supabase_admin


def main():
    parser = argparse.ArgumentParser(description="Provision a Scripts Teacher/Admin account.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--role", default="teacher", choices=["teacher", "admin"])
    args = parser.parse_args()

    sb = get_supabase_admin()
    created = sb.auth.admin.create_user(
        {
            "email": args.email.lower(),
            "password": args.password,
            "email_confirm": True,
            "user_metadata": {"full_name": args.name, "role": args.role},
        }
    )
    uid = created.user.id
    profile_row = {
        "id": uid,
        "email": args.email.lower(),
        "full_name": args.name,
        "role": args.role,
        "is_active": True,
    }
    try:
        sb.table("profiles").upsert(profile_row).execute()
    except Exception as exc:
        err_str = str(exc)
        if "auth_user_id" in err_str or "phone_number" in err_str or "23502" in err_str:
            sb.table("profiles").upsert(
                {**profile_row, "auth_user_id": uid, "phone_number": "0000000000"}
            ).execute()
        else:
            raise
    sb.table("teacher_profiles").upsert({"profile_id": uid}).execute()
    print(f"Provisioned {args.role} account: {args.email} (id={uid})")


if __name__ == "__main__":
    main()
