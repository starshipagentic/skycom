"""Read-only diagnosis of cmux connection failures; no install-time side effects."""
import socket


def diagnose(path, timeout=0.3):
    """Observe a server rejection without sending commands or retrying a mutation.

    cmux can reject ancestry before the CLI writes its request. The CLI then
    reports EPIPE, losing the server's explanation. Silence is not health proof.
    """
    if not path:
        return {'kind': 'unknown', 'detail': 'No cmux socket path was resolved'}
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(timeout)
            client.connect(str(path))
            reply = client.recv(4096).decode('utf-8', errors='replace').strip()
    except FileNotFoundError:
        return {'kind': 'missing_socket', 'detail': 'cmux socket does not exist'}
    except PermissionError:
        return {'kind': 'socket_permission', 'detail': 'OS denied access to the cmux socket'}
    except ConnectionRefusedError:
        return {'kind': 'stale_socket', 'detail': 'No listener accepts this cmux socket'}
    except TimeoutError:
        return {'kind': 'unknown', 'detail': 'No immediate server rejection; connection health remains unverified'}
    except (OSError, ValueError) as exc:
        return {'kind': 'unknown', 'detail': type(exc).__name__}
    if 'only processes started inside cmux' in reply:
        return {
            'kind': 'ancestry_restricted',
            'detail': 'cmux is enforcing processes-started-inside-cmux access; external Skycom cannot connect',
            'server_reply': reply,
            'prerequisite': 'Configure supported external automation access in cmux and verify the running listener applies it',
        }
    return {'kind': 'server_rejection' if reply else 'closed', 'detail': reply or 'cmux closed the connection before a request'}
