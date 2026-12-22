"""One fixed backup-failure message. The installed unit defaults to preview."""
import http.client
import json
import os
from pathlib import Path
import re
import sys

MESSAGE = "备份任务失败，请回到服务器检查。"
HOST = "wxpusher.zjiecode.com"
PATH = "/api/send/message/simple-push"
MAX_RESPONSE = 16384


def read_spt():
    directory = Path(os.environ["CREDENTIALS_DIRECTORY"])
    if not directory.is_absolute():
        raise ValueError()
    with (directory / "wxpusher-spt").open("rb") as stream:
        raw = stream.read(1025)
    if len(raw) > 1024 or not re.fullmatch(rb"SPT_[!-~]+\r?\n?", raw):
        raise ValueError()
    return raw.rstrip(b"\r\n").decode("ascii")


def accepted(payload):
    if not isinstance(payload, dict) or payload.get("code") != 1000:
        return False
    targets = payload.get("data")
    return (isinstance(targets, list) and len(targets) == 1
            and isinstance(targets[0], dict) and targets[0].get("code") == 1000)


def send_once(spt):
    body = json.dumps({"spt": spt, "content": MESSAGE}, ensure_ascii=False)
    # Direct HTTPS, default certificate checks, no proxy, redirect or retry.
    conn = http.client.HTTPSConnection(HOST, timeout=5)
    try:
        conn.request("POST", PATH, body=body.encode("utf-8"),
                     headers={"Content-Type": "application/json; charset=utf-8"})
        response = conn.getresponse()
        if response.status != 200:
            return False
        raw = response.read(MAX_RESPONSE + 1)
        return len(raw) <= MAX_RESPONSE and accepted(json.loads(raw))
    finally:
        conn.close()


def main(args):
    if args == ["--preview"]:
        print(MESSAGE)
        return 0
    if args != ["--send"]:
        print("usage: notify.py --preview | --send", file=sys.stderr)
        return 2
    # Never echo exceptions, arguments or response bodies to the journal.
    try:
        spt = read_spt()
    except Exception:
        print("无法读取有效的个人令牌。", file=sys.stderr)
        return 2
    try:
        if send_once(spt):
            print("接口已受理，请在手机消息列表核对。")
            return 0
    except Exception:
        pass
    print("无法确认接口已受理，请先检查手机消息列表。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
