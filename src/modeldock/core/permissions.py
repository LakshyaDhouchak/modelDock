
"""Private filesystem permissions for ModelDock's sensitive data."""

import os
from pathlib import Path


def secure_directory(path: Path) -> None:
    """Create a private directory and enforce its permissions."""
    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)

        if os.name == "posix":
            path.chmod(0o700)
        elif os.name == "nt":
            _secure_windows(path, directory=True)
        else:
            raise OSError(
                f"Unsupported operating system for filesystem security: {os.name}"
            )
    except OSError:
        raise


def secure_file(path: Path) -> None:
    """Enforce private permissions on an existing regular file."""
    if not path.is_file():
        raise FileNotFoundError(path)

    if os.name == "posix":
        path.chmod(0o600)
    elif os.name == "nt":
        _secure_windows(path, directory=False)
    else:
        raise OSError(
            f"Unsupported operating system for filesystem security: {os.name}"
        )


def _secure_windows(path: Path, *, directory: bool) -> None:
    """Apply a protected Windows DACL for the current user, SYSTEM and admins."""
    try:
        import win32api
        import win32security
        import ntsecuritycon
    except ImportError as exc:
        raise OSError(
            "Windows filesystem security requires pywin32"
        ) from exc

    token = win32security.OpenProcessToken(
        win32api.GetCurrentProcess(),
        win32security.TOKEN_QUERY,
    )

    try:
        user_sid = win32security.GetTokenInformation(
            token,
            win32security.TokenUser,
        )[0]
    finally:
        win32api.CloseHandle(token)

    system_sid = win32security.CreateWellKnownSid(
        win32security.WinLocalSystemSid,
        None,
    )

    administrators_sid = win32security.CreateWellKnownSid(
        win32security.WinBuiltinAdministratorsSid,
        None,
    )

    acl = win32security.ACL()

    inheritance_flags = 0
    if directory:
        inheritance_flags = (
            win32security.OBJECT_INHERIT_ACE
            | win32security.CONTAINER_INHERIT_ACE
        )

    for sid in (user_sid, system_sid, administrators_sid):
        acl.AddAccessAllowedAceEx(
            win32security.ACL_REVISION_DS,
            inheritance_flags,
            ntsecuritycon.FILE_ALL_ACCESS,
            sid,
        )

    security_information = (
        win32security.DACL_SECURITY_INFORMATION
        | win32security.PROTECTED_DACL_SECURITY_INFORMATION
    )

    win32security.SetNamedSecurityInfo(
        str(path),
        win32security.SE_FILE_OBJECT,
        security_information,
        None,
        None,
        acl,
        None,
    )
