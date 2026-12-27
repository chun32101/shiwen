"""Initialize a new read-only directory connection and dispatch account operations."""
import threading
import reader

warm_lock=threading.Lock()
last_ready=None

def _mobile_sync(headers):
    # The response is not used or persisted.
    reader.request(reader.API+'/mobileSync',body={'inBackground':0},headers=headers)

def initialize():
    global last_ready
    with warm_lock:
        session=reader.client
        with session.lock:
            if not session.status()['logged']:raise ValueError('请先扫码连接微信读书。')
            seq=session.seq
            if last_ready==seq:return
        session.call_with_refresh(_mobile_sync)
        with session.lock:
            if session.seq==seq:
                last_ready=seq
