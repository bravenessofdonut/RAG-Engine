"""Declarative category layout. No paths outside the documentation tree."""
import json
import re

CONFIG = "문서관리/분류-설정.json"
RESERVED = {"문서관리","필수지침","개발/모듈"}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def safe_folder(path):
    return (isinstance(path,str) and len(path.encode()) <= 160 and
            re.fullmatch(r"[가-힣A-Za-z0-9_-]{1,50}(/[가-힣A-Za-z0-9_-]{1,50}){0,5}",path)
            and not any(under(path, r) for r in RESERVED))


def under(path, root):
    return path == root or path.startswith(root+"/")


class Index(dict):
    layout = None


def validate_layout(obj):
    check(isinstance(obj,dict) and set(obj)=={"version","categories","dated","include"}
          and obj["version"]==1, "분류 설정 버전 또는 필드 오류")
    cats, dated, inc = obj["categories"], obj["dated"], obj["include"]
    check(isinstance(cats,list) and 1<=len(cats)<=80 and all(map(safe_folder,cats))
          and len({x.casefold() for x in cats})==len(cats), "분류 경로 또는 중복 확인")
    check(all("/" not in x or x.rpartition("/")[0] in cats for x in cats), "상위 분류 누락")
    check(isinstance(dated,list) and all(x in cats for x in dated), "날짜 분류 오류")
    check(isinstance(inc,dict) and all(x in cats and isinstance(v,list)
          and all(y in cats and y!=x for y in v) for x,v in inc.items()),"공통 적용 분류 오류")
    return obj


def decode_layout(raw):
    check(len(raw)<=64000, "분류 설정 크기 초과")
    return validate_layout(json.loads(raw))
