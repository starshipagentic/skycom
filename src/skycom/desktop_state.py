"""Desktop observations, not a universal permission to run or stop work."""
import time


def classify(frontmost, session_present, lock_flag):
    # Missing/private Quartz keys are not evidence that the owner unlocked.
    signal = 'reported_locked' if lock_flag is True else 'reported_unlocked' if lock_flag is False else 'unknown'
    return {
        'frontmost': frontmost,
        'session_present': session_present,
        'lock_signal': signal,
        'foreground_task_ready': bool(session_present and frontmost and
                                      frontmost != 'loginwindow' and lock_flag is not True),
        'scope': 'Foreground-task preflight only; does not prohibit background work or prove physical lock state.',
    }


def observe():
    import Quartz
    from skycom.native_app import frontmost_application
    front = frontmost_application()
    session = Quartz.CGSessionCopyCurrentDictionary()
    result = classify(str(front.localizedName()) if front else None,
                      session is not None,
                      session.get('CGSSessionScreenIsLocked') if session is not None else None)
    result['observed_at'] = time.time()
    return result
