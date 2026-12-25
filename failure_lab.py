"""Read-only exercise for the v0.1.0 samples. No units or commands are run."""

# Only the directives used in this exercise. Never load machine configuration.
LINK = "OnFailure=wxpusher-alert.service"
COMMAND = "/usr/bin/python3 -I -B /usr/local/libexec/systemd-wxpusher/notify.py"
PREVIEW = "ExecStart=" + COMMAND + " --preview"
SEND = "ExecStart=" + COMMAND + " --send"
CREDENTIAL = "LoadCredential=wxpusher-spt:/etc/systemd-wxpusher/spt"
BASE = ("Type=oneshot", PREVIEW, "PrivateNetwork=yes")
DROP_IN = ("PrivateNetwork=no", CREDENTIAL, "ExecStart=", SEND)


def inspect_plan(link, directives, failed=True):
    """Fold the small, closed vocabulary above, preserving ExecStart order."""
    if not failed:
        return (), "no-failure"
    if link != LINK:
        return (), "no-link"
    if directives[:1] != ("Type=oneshot",):
        return (), "unknown"

    commands = []
    private = None
    credential = False
    for line in directives[1:]:
        if line == "ExecStart=":
            commands.clear()
        elif line in (PREVIEW, SEND):
            commands.append("preview" if line == PREVIEW else "send")
        elif line in ("PrivateNetwork=yes", "PrivateNetwork=no"):
            private = line == "PrivateNetwork=yes"
        elif line == CREDENTIAL:
            credential = True
        else:
            return (), "unknown"

    plan = tuple(commands)
    if not plan:
        return plan, "no-command"
    if plan.count("send") > 1:
        return plan, "repeated-send"
    if plan == ("preview",):
        return plan, "preview-only"
    if "send" not in plan or private is None:
        return plan, "unknown"
    if not credential:
        return plan, "no-credential"
    if private:
        return plan, "isolated"
    if plan == ("preview", "send"):
        return plan, "retained-preview"
    if plan == ("send",):
        return plan, "send-configured"
    return plan, "unknown"


def omit(directive):
    return BASE + tuple(line for line in DROP_IN if line != directive)


CASES = (
    ("备份成功", LINK, BASE, False),
    ("未关联提醒", "", BASE, True),
    ("原版默认", LINK, BASE, True),
    ("完整覆盖", LINK, BASE + DROP_IN, True),
    ("漏掉空赋值", LINK, omit("ExecStart="), True),
    ("漏掉网络设置", LINK, omit("PrivateNetwork=no"), True),
    ("漏掉凭据设置", LINK, omit(CREDENTIAL), True),
    ("漏掉发送命令", LINK, omit(SEND), True),
    ("额外追加发送", LINK, BASE + DROP_IN + (SEND,), True),
)


def main():
    print("合成场景 | 提醒命令顺序 | 静态判断")
    for label, link, directives, failed in CASES:
        plan, finding = inspect_plan(link, directives, failed)
        print(label, " -> ".join(plan) or "无", finding, sep=" | ")
    print("仅推演配置。未启动服务、读取凭据或发送消息。")


if __name__ == "__main__":
    main()
