"""Logging estruturado com redação de segredos."""
from __future__ import annotations
import json, logging, re, time
_PATTERNS=[
 re.compile(r'(?i)(authorization\s*[:=]\s*bearer\s+)\S+'),
 re.compile(r'(?i)((?:token|api[_-]?key|password|secret)\s*[:=]\s*)\S+'),
 re.compile(r'\b[a-f0-9]{48,}\b',re.I),
]
def redact(value):
    text=str(value)
    for pattern in _PATTERNS:
        text=pattern.sub(lambda m:(m.group(1)+'<redacted>') if m.groups() else '<redacted>',text)
    return text
class RedactingFilter(logging.Filter):
    def filter(self,record):
        record.msg=redact(record.getMessage()); record.args=(); return True
def log_event(logger,event,**fields):
    payload={'ts':time.time(),'event':event,**{k:redact(v) if isinstance(v,str) else v for k,v in fields.items()}}
    logger.info(json.dumps(payload,ensure_ascii=False,default=str))
def error_payload(message,code='erro'):
    return {'status':'erro','code':code,'result':redact(message)}
