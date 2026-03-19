def safe_logout(client):
    if client is None:
        return False

    user = getattr(client, "user", None)
    connection = getattr(client, "_connection", None)
    logout_succeeded = False

    try:
        if user is not None:
            user.logout()
            logout_succeeded = True
    except Exception:
        logout_succeeded = False
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass

    return logout_succeeded
