#!/usr/bin/env python3
"""
PRISMXP AI — Administrator Provisioning CLI

Secure, auditable tool for promoting existing user accounts to administrative roles
('admin' or 'superadmin') or inspecting current administrative accounts.

Usage:
    # 1. Promote an existing user with interactive confirmation
    python scripts/provision_admin.py --email user@example.com --role admin

    # 2. Promote with explicit non-interactive confirmation (CI / automation)
    python scripts/provision_admin.py --email user@example.com --role admin --confirm

    # 3. Promote to superadmin role
    python scripts/provision_admin.py --email user@example.com --role superadmin --confirm

    # 4. List all existing administrative accounts
    python scripts/provision_admin.py --list
"""

import argparse
import sys
from pathlib import Path

# Ensure project root is in sys.path
repo_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(repo_root))

from sqlalchemy import select
from sqlalchemy.engine import make_url

from backend.config import settings
from backend.database.connection import SessionLocal
from backend.database.models import UserDB
from backend.services.admin_provisioning_service import (
    ALLOWED_ADMIN_ROLES,
    AdminProvisioningError,
    AdminProvisioningService,
)


def get_safe_target_db() -> str:
    """Return a sanitized representation of the target database without passwords or credentials."""
    try:
        url = make_url(settings.DATABASE_URL)
        return url.render_as_string(hide_password=True)
    except Exception:
        return "configured DATABASE_URL"


def list_administrators(db) -> int:
    """Print all existing administrative accounts in the database."""
    safe_db = get_safe_target_db()
    statement = (
        select(UserDB)
        .where(UserDB.role.in_(list(ALLOWED_ADMIN_ROLES)))
        .order_by(UserDB.created_at.asc())
    )
    admins = list(db.scalars(statement).all())

    print("\n========================================================")
    print("PRISMXP AI — Existing Administrative Accounts")
    print(f"Target Database: {safe_db}")
    print("========================================================")
    if not admins:
        print("No administrative accounts found in the database.")
        print("All users currently hold the 'customer' role.")
        print("========================================================\n")
        return 0

    print(f"Total administrators found: {len(admins)}\n")
    for idx, admin in enumerate(admins, start=1):
        status_flag = "ACTIVE" if (admin.is_active and admin.account_status == "active") else "INACTIVE/SUSPENDED"
        print(f"[{idx}] ID:     {admin.id}")
        print(f"    Email:  {admin.email}")
        print(f"    Role:   {admin.role}")
        print(f"    Status: {admin.account_status} ({status_flag})")
        print(f"    Created:{admin.created_at}")
        print("--------------------------------------------------------")
    print()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="PRISMXP AI — Secure Administrator Provisioning Tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--email",
        type=str,
        help="Email address of the existing user account to promote.",
    )
    group.add_argument(
        "--list",
        action="store_true",
        help="List all accounts currently assigned an administrative role.",
    )

    parser.add_argument(
        "--role",
        type=str,
        default="admin",
        choices=sorted(ALLOWED_ADMIN_ROLES),
        help="Target administrative role to assign (default: 'admin').",
    )
    parser.add_argument(
        "--set-initial-password",
        action="store_true",
        help="Establish an initial password for an existing OAuth-only account that has no password.",
    )
    parser.add_argument(
        "--confirm",
        "--yes",
        action="store_true",
        dest="confirm",
        help="Explicitly confirm the role mutation (required for non-interactive execution).",
    )

    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.list:
            return list_administrators(db)

        service = AdminProvisioningService(db)
        target_email = args.email.strip().lower()

        safe_db = get_safe_target_db()

        # Handle initial password setup operation
        if args.set_initial_password:
            if "--role" in sys.argv:
                print(
                    "Error: Cannot combine --set-initial-password with --role. "
                    "Initial password setup and administrative role promotion must be separate operations.",
                    file=sys.stderr,
                )
                return 1

            print("\n========================================================")
            print("PRISMXP AI — Initial Password Setup for OAuth-Only Account")
            print(f"Target Database: {safe_db}")
            print(f"Target Account:  {target_email}")
            print("========================================================\n")

            try:
                import getpass
                password = getpass.getpass("Enter initial password (minimum 8 characters): ")
                confirm_password = getpass.getpass("Confirm initial password: ")
            except (KeyboardInterrupt, EOFError):
                print("\nOperation cancelled.", file=sys.stderr)
                return 1

            if password != confirm_password:
                print("\n[ERROR]: Passwords do not match. Aborting.\n", file=sys.stderr)
                return 1

            if len(password) < 8:
                print("\n[ERROR]: Password must be at least 8 characters long.\n", file=sys.stderr)
                return 1

            if len(password) > 128:
                print("\n[ERROR]: Password cannot exceed 128 characters.\n", file=sys.stderr)
                return 1

            confirmed = args.confirm
            if not confirmed:
                if sys.stdin.isatty():
                    prompt_msg = (
                        f"\n[SECURITY CONFIRMATION]\n"
                        f"Target Database: {safe_db}\n"
                        f"Target Account:  {target_email}\n"
                        f"You are about to establish an initial password for account '{target_email}'.\n"
                        f"Do you want to proceed? [y/N]: "
                    )
                    try:
                        user_input = input(prompt_msg).strip().lower()
                        if user_input in ("y", "yes"):
                            confirmed = True
                        else:
                            print("Operation aborted by user.")
                            return 1
                    except (KeyboardInterrupt, EOFError):
                        print("\nOperation cancelled.")
                        return 1
                else:
                    print(f"Error: Target Database: {safe_db}")
                    print("The --confirm flag is required when running in non-interactive environments.")
                    return 1

            updated_user = service.set_initial_password(
                email=target_email,
                password=password,
                operator_id=None,
                confirm=confirmed,
            )

            print("\n========================================================")
            print("INITIAL PASSWORD SETUP SUCCESSFUL")
            print("========================================================")
            print(f"Target Database: {safe_db}")
            print(f"User ID:         {updated_user.id}")
            print(f"Email:           {updated_user.email}")
            print(f"Current Role:    {updated_user.role}")
            print(f"Status:          {updated_user.account_status}")
            print(f"Audit Action:    admin.set_password")
            print("========================================================\n")
            return 0

        # Prompt for confirmation if not explicitly provided via flag
        confirmed = args.confirm
        if not confirmed:
            if sys.stdin.isatty():
                prompt_msg = (
                    f"\n[SECURITY CONFIRMATION]\n"
                    f"Target Database: {safe_db}\n"
                    f"Target Account:  {target_email}\n"
                    f"Target Role:     {args.role}\n"
                    f"You are about to promote existing account '{target_email}' to role '{args.role}'.\n"
                    f"This will grant privileged administrative access to the platform.\n"
                    f"Do you want to proceed? [y/N]: "
                )
                try:
                    user_input = input(prompt_msg).strip().lower()
                    if user_input in ("y", "yes"):
                        confirmed = True
                    else:
                        print("Operation aborted by user.")
                        return 1
                except (KeyboardInterrupt, EOFError):
                    print("\nOperation cancelled.")
                    return 1
            else:
                print(f"Error: Target Database: {safe_db}")
                print("The --confirm flag is required when running in non-interactive environments.")
                return 1

        # Execute provisioning
        promoted_user = service.promote_to_admin(
            email=target_email,
            role=args.role,
            operator_id=None,  # CLI execution truthfully logged as system:cli_provisioning
            confirm=confirmed,
        )

        print("\n========================================================")
        print("ADMINISTRATOR PROVISIONING SUCCESSFUL")
        print("========================================================")
        print(f"Target Database: {safe_db}")
        print(f"User ID:         {promoted_user.id}")
        print(f"Email:           {promoted_user.email}")
        print(f"Assigned Role:   {promoted_user.role}")
        print(f"Status:          {promoted_user.account_status}")
        print(f"Audit Action:    admin.provision_role")
        print("========================================================\n")
        return 0

    except AdminProvisioningError as e:
        print(f"\n[PROVISIONING ERROR]: {e}\n", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"\n[UNEXPECTED ERROR]: {e}\n", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
