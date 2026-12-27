"""Low-level WeRead article listing, identified by a specific public account."""
import reader
import directory
import accounts

def account_for(bid):
    with accounts.pick_lock:
        info=accounts.picks.get(bid)
    if info:return info
    from archive_jobs import known
    info=known(bid)
    if not info: raise ValueError('请先查找并选择公众号。')
    return info

def request_page(bid,offset):
    directory.initialize()
    if not accounts.ID.fullmatch(bid) or offset<0: raise ValueError('公众号标识或页码无效。')
    params={'bookId':bid,'count':50}
    params.update({'offset':offset} if offset else {'synckey':0})
    result=reader.client.get('/mp/chapters',params)
    if not isinstance(result.get('data'),list): raise ValueError('微信读书未提供可解析的目录，进度已保留。')
    return result
