"""
Trusted backend provisioning script for an Administrator/Teacher account.
Creates the user in Supabase Auth, profiles, and teacher_profiles idempotently
without resetting an already-provisioned account's password.

Usage:
  cd backend
  python scripts/provision_admin.py --username malathy --email malathy@scripts.edu --password "malathy@123" --name "Malathy (Admin)"
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.supabase_client import first_or_none, get_supabase_admin


def main():
    parser = argparse.ArgumentParser(description="Provision a Scripts Admin/Teacher account.")
    parser.add_argument("--username", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--role", default="admin", choices=["admin", "teacher"])
    args = parser.parse_args()

    sb = get_supabase_admin()
    email_lower = args.email.lower().strip()
    username_lower = args.username.lower().strip()

    existing_users = sb.auth.admin.list_users()
    matched = next((u for u in existing_users if (u.email or "").lower() == email_lower), None)

    if matched:
        uid = matched.id
        # Do NOT reset existing password on re-run; only ensure metadata username is set
        sb.auth.admin.update_user_by_id(
            uid,
            {"user_metadata": {"full_name": args.name, "role": args.role, "username": username_lower}},
        )
        print(f"Existing auth user preserved (password unchanged): {email_lower} (id={uid})")
    else:
        created = sb.auth.admin.create_user(
            {
                "email": email_lower,
                "password": args.password,
                "email_confirm": True,
                "user_metadata": {"full_name": args.name, "role": args.role, "username": username_lower},
            }
        )
        uid = created.user.id
        print(f"Created new {args.role} auth user: {email_lower} (id={uid})")

    profile_row = {
        "id": uid,
        "email": email_lower,
        "full_name": args.name,
        "role": args.role,
        "is_active": True,
    }
    try:
        sb.table("profiles").upsert({**profile_row, "username": username_lower}).execute()
    except Exception:
        # Fallback if profiles.username column hasn't been added via SQL yet
        sb.table("profiles").upsert(profile_row).execute()

    sb.table("teacher_profiles").upsert({"profile_id": uid}, on_conflict="profile_id").execute()
    prof = first_or_none(sb.table("profiles").select("id, email, role").eq("id", uid))
    print(f"Verified profile in DB: {prof}")


if __name__ == "__main__":
    main()
