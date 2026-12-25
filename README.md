# systemd-wxpusher

一个备份任务进入 `failed` 时，用 WxPusher 给自己的手机发一句「备份任务失败，请回到服务器检查。」备份成功时不触发。适合由 systemd 系统服务运行、失败能返回非零状态的单个备份任务。计时器触发备份时，接入的是对应的 `.service`。

由 WxPusher 团队独立维护，含自有产品推广。文档、代码与测试由 AI 辅助制作。此示例与 systemd 项目无隶属关系，非 systemd 官方组件。

[日志有失败短句，手机为什么没收到？](FAILURE-LAB.md) 用九个离线例子对比预览、漏配和重复发送。练习文件在当前分支，v0.1.0 压缩包内没有这份练习。

## 1. 先看效果，完全离线

下载 [v0.1.0 源码包](https://github.com/cicdworker/systemd-wxpusher/releases/tag/v0.1.0)，解压并审阅文件，在解压目录执行。仅需 Python 3.9 及以上和标准库。

```sh
python3 -I -B notify.py --preview
python3 -B -m unittest -v test_notify
```

第一行输出固定短句。第二行用合成数据模拟令牌读取和 HTTPS，检查请求、返回码、异常脱敏和单元文件文本。两条命令都不取真实凭据，不发消息。离线测试未覆盖 Linux 实机启动与手机投递。

## 2. 用一次性失败单元验证触发

以下为读者自选操作。请在个人 Linux 测试机上使用系统级 systemd 252+、可用的网络命名空间、`/usr/bin/python3` 和 `/usr/bin/false`。确认下列安装路径和同名单元均未占用，机器也没有全局故障通知规则，以免误报或覆盖已有设置。

```sh
sudo install -D -m 0644 notify.py /usr/local/libexec/systemd-wxpusher/notify.py
sudo install -m 0644 wxpusher-alert.service wxpusher-demo.service /etc/systemd/system/
sudo systemd-analyze verify /etc/systemd/system/wxpusher-alert.service /etc/systemd/system/wxpusher-demo.service
sudo systemctl daemon-reload
```

先处理校验报错，再继续。以下命令分开运行。

```sh
sudo systemctl start wxpusher-demo.service
```

演练单元只执行 `/usr/bin/false`，因此上面的命令**预期报错**，不会运行任何备份。`OnFailure=` 异步启动提醒单元，稍等片刻再检查。

```sh
sudo systemctl show wxpusher-demo.service -p ActiveState -p Result
sudo journalctl -u wxpusher-alert.service -n 10 --no-pager
```

应看到演练单元的 `ActiveState=failed`、`Result=exit-code` 和提醒单元刚打印的短句。默认提醒服务使用 `--preview`，有独立网络命名空间，也不加载令牌。无需 `enable`。

## 3. 选择接入个人手机

从 [WxPusher 官网](https://wxpusher.zjiecode.com/?utm_source=github&utm_medium=integration&utm_campaign=systemd-failure-202612&utm_content=home) 安装手机客户端并登录，进入「我的 → SPT」获取个人推送令牌。妥善保管令牌，避免写进命令、环境变量、单元名、截图或工单。

在可信、无录屏或输入审计的交互终端执行完整命令。只在隐藏输入提示出现后输入令牌并回车。**不要拆开执行** `systemd-ask-password`，它会把输入写到标准输出，下面已将其重定向至仅 root 可读写的文件。

```sh
sudo install -d -m 0700 /etc/systemd-wxpusher
sudo sh -c 'test -t 0 && umask 077 && set -C && /usr/bin/systemd-ask-password --echo=no "WxPusher SPT" > /etc/systemd-wxpusher/spt'
sudo test -s /etc/systemd-wxpusher/spt && echo OK
```

看到 `OK` 再继续。命令拒绝覆盖已有文件。若输入中断，请先确认是否留下了本次新建的空文件。源文件以明文保存在磁盘上，需保护好主机、备份与快照。`LoadCredential=` 在单元启动时将凭据提供给动态用户，脚本只从 `$CREDENTIALS_DIRECTORY/wxpusher-spt` 读取。

以下配置替换预览命令并允许网络访问。启用后，**再次触发演练将尝试向自己的账号发送真实消息**，若介意模拟故障的文案，请停留在上一步。

```sh
sudo install -D -m 0644 send.conf /etc/systemd/system/wxpusher-alert.service.d/send.conf
sudo systemctl daemon-reload
sudo systemctl reset-failed wxpusher-demo.service
sudo systemctl start wxpusher-demo.service
```

最后一条仍然预期报错。等提醒单元运行结束，再查看刚才的日志和手机消息列表。

- 看到「接口已受理」，说明 HTTPS 返回 200，顶层和唯一目标的 `code` 均为 `1000`。按时间和固定短句核对手机收件。列表有消息却没有横幅时，检查通知权限、静音和后台限制。
- 如果看不到消息，检查登录账号、令牌有效性、系统证书、DNS 和到 `wxpusher.zjiecode.com` 的直连 HTTPS。脚本不跟随重定向，不自动重试。超时后消息仍可能到达，先查看列表再决定是否重试。
- 正文只含固定短句，令牌随 HTTPS POST 的 JSON 请求体发送到 WxPusher。脚本不上传服务名、主机名、备份内容或日志。服务端仍可看到网络来源和请求时间。不要启用请求体调试或记录令牌。

## 4. 接到自己的一个备份任务

先核对备份脚本确实能将失败传给 systemd。若命令吞掉错误、忽略退出码，或备份没有按计划启动，可能不会进入 `failed`。以下假设已有的单元名为 `my-backup.service`。只为该单元新增一个未被占用的专用配置文件 `/etc/systemd/system/my-backup.service.d/90-wxpusher.conf`，内容如下。

```ini
[Unit]
OnFailure=wxpusher-alert.service
```

执行 `sudo systemctl daemon-reload`，再用 `systemctl show my-backup.service -p OnFailure` 核对。正常等待下一次备份，无须故意破坏备份任务。成功不会触发此提醒。提醒服务每分钟最多启动三次，含预览。并发触发可能合并，网络故障也可能漏报。请保留原有备份检查与监控。

## 5. 停用

- 回到离线预览时，只移除此示例新增的 `/etc/systemd/system/wxpusher-alert.service.d/send.conf` 并执行 `sudo systemctl daemon-reload`。已经发出的请求无法撤回。
- 完全解除关联时，再移除刚新增的 `90-wxpusher.conf` 并重新加载，核对 `OnFailure`。只移除本例创建的文件，保留其他配置。演练留下的失败状态可以用 `sudo systemctl reset-failed wxpusher-demo.service` 清除。
- 确认无其他引用或运行中的提醒后，清理本例安装的两个单元、脚本及 `/etc/systemd-wxpusher/spt`，再重新加载。令牌若已泄露，请及时在客户端重置并更新其他使用处。

## 公开参考

[systemd.unit 的 OnFailure](https://manpages.debian.org/bookworm/systemd/systemd.unit.5.en.html) · [systemd.service 的 oneshot](https://manpages.debian.org/bookworm/systemd/systemd.service.5.en.html) · [systemd.exec 的 LoadCredential](https://manpages.debian.org/bookworm/systemd/systemd.exec.5.en.html) · [systemd-ask-password](https://manpages.debian.org/bookworm/systemd/systemd-ask-password.1.en.html) · [WxPusher 个人推送接口](https://wxpusher.zjiecode.com/docs/spt.html)
