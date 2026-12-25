# 日志里有「备份任务失败」，手机为什么没收到？

看到「备份任务失败，请回到服务器检查。」这句话，先确认它出现在哪里。仓库里的 [notify.py](notify.py) 在预览模式下会把这句话打印出来，然后以 0 退出。发送模式把它放进请求正文，接口确认受理时，日志里才会出现「接口已受理，请在手机消息列表核对。」

## 两分钟做一次离线排查

先猜一个结果。在 [send.conf](send.conf) 里，带 `--send` 的那行前面有一行空的 `ExecStart=`。少了它，会发两次吗？

把 [failure_lab.py](failure_lab.py) 和 [test_failure_lab.py](test_failure_lab.py) 放在同一目录。审阅后用 Python 3.9+ 运行，无需 Linux、管理员权限或令牌。

```sh
python3 -I -B failure_lab.py
python3 -I -B test_failure_lab.py
```

第一条打印九种合成情形，第二条自测，包括对发送配置四行取舍的全部 16 种组合。程序只处理写在代码里的示例指令，不读取系统配置，不执行其中的命令。

| 假设条件 | 提醒命令顺序 | 应先核对什么 |
| --- | --- | --- |
| 备份成功 | 无 | 这条规则只关注失败 |
| 失败但没有关联提醒 | 无 | 在备份的服务单元里核对 `OnFailure=` |
| 默认配置 | preview | 出现固定短句符合预期，未发送 |
| 完整覆盖 | send | 具备样例的发送配置，仍需核对运行结果 |
| 漏掉空的 `ExecStart=` | preview → send | 前一条成功后才运行下一条，只有一次发送机会 |
| 漏掉 `PrivateNetwork=no` | send | 沿用样例的网络隔离，无法直连外部接口 |
| 漏掉 `LoadCredential=` 设置 | send | 按样例没有其他凭据来源，脚本无法取到令牌 |
| 只清空命令，漏掉新的命令 | 无 | 此样例失去启动命令，检查单元有效性 |
| 再追加一条发送命令 | send → send | 首条成功后还会运行第二条，存在重复提醒风险 |

为什么少一行会留下两条命令？[提醒单元](wxpusher-alert.service) 使用 `Type=oneshot`。按 [systemd.service 的 ExecStart 规则](https://manpages.debian.org/bookworm/systemd/systemd.service.5.en.html)，可重复设置启动命令，空赋值才会清掉前面的列表。这里的命令都没有忽略失败的前缀。若第一条失败，后面的命令就不会执行。

## 回到自己的测试机，分三处核对

1. **备份有没有进入失败状态？** 对照[演练单元](wxpusher-demo.service)。[OnFailure](https://manpages.debian.org/bookworm/systemd/systemd.unit.5.en.html) 关注备份服务进入 `failed` 的时刻。定时器没有触发、任务根本没跑时，单靠这条规则无法发现漏跑。
2. **提醒服务要执行几条命令？** 按加载顺序对照基础单元与覆盖文件，找到最后一次空赋值，从它后面数命令。再核对 [PrivateNetwork 和 LoadCredential](https://manpages.debian.org/bookworm/systemd/systemd.exec.5.en.html)。上表假设提醒服务可以启动，实际还可能遇到启动限流、凭据源不可读等问题。
3. **脚本确认受理了吗？** 本例 `--preview` 和接口确认受理都可返回 0。看到「无法确认接口已受理」时，先在手机消息列表查收再决定是否重试。仅查看文本和退出码，勿公开配置、凭据或完整日志。

想验证首次收件，可以先从 [WxPusher 官网](https://wxpusher.zjiecode.com/?utm_source=systemd&utm_medium=integration&utm_campaign=unit-failure&utm_content=guide-home) 下载客户端并登录。按 [README](README.md) 第 2 节在隔离测试机完成预览，需要实发时再按第 3 节使用自己的[个人推送令牌](https://wxpusher.zjiecode.com/docs/spt.html?utm_source=systemd&utm_medium=integration&utm_campaign=unit-failure&utm_content=guide-spt#get)。确认收件后，第 4 节说明怎样只关联一个备份服务。不要故意让真实备份失败。

WxPusher 团队独立维护，AI 辅助编写和测试，与 systemd 项目无隶属关系。本练习只推演 v0.1.0 示例相关的几条配置，未模拟重启策略、并发或启动限流。未在真实 systemd 上加载单元、执行命令或验证手机收件。
