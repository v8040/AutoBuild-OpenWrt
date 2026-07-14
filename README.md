# OpenWrt 固件云编译

通过 GitHub Actions 构建 OpenWrt 与 Armbian 固件和软件包, 产物发布到 [Releases](https://github.com/v8040/AutoBuild-OpenWrt/releases)

## 项目说明

- OpenWrt 源码: [LEDE](https://github.com/coolsnowwolf/lede), [ImmortalWrt](https://github.com/immortalwrt/immortalwrt), [hanwckf](https://github.com/hanwckf/immortalwrt-mt798x)
- 云编译方法: [P3TERX](https://github.com/P3TERX/Actions-OpenWrt), [ophub](https://github.com/ophub/amlogic-s9xxx-openwrt), [Haiibo](https://github.com/haiibo/OpenWrt)
- 固件打包: [Flippy](https://github.com/unifreq/openwrt_packit), [ophub](https://github.com/ophub/kernel)
- 固件插件为最新版本, 稳定性优先时请使用已验证的旧版本
- 首次使用请全新安装, 避免升级失败或其他兼容问题

## 插件预览

ARMv8 固件插件预览见 [预览图](https://image.v8040v.top/file/faad25abd01fe8a4bd969.png)
ramips 固件参照 ARMv8 预览, 集成 ddns 和 ZeroTier, 不含存储, 下载和 USB 相关插件

## 定制固件

1. 登录 GitHub 并 Fork 此仓库
2. 修改 `configs` 目录对应文件增删插件, 或上传自定义 `xx.config`
3. 插件名称和功能参考 [Applications 添加插件应用说明](https://www.right.com.cn/forum/thread-3682029-1-1.html)
4. 修改默认 IP, 插件包等设置时编辑 `scripts/common.sh` 和 `scripts/<分支名>.sh`; 添加设备和分支时编辑 `configs/manifest.yaml`
5. 修改 `.github/workflows/` 下的 workflow 后在 Actions 页面手动触发
6. 编译约需 1-5 小时, 完成后在 Releases 对应 Tag 下载固件

构建配置与工作流细节见 [配置说明](./docs/configuration.md) 和 [工作流说明](./docs/workflows.md)

## 使用提示

- 本项目 workflow, scripts 和文档来源于 GitHub 上的开源项目
- 本项目仅供自用, 欢迎在遵守规则的前提下使用, 下载和 Fork
- 不提供技术支持和教程, 不保证无 BUG
- 不对使用本固件造成的任何损失承担责任
- 禁止用于商业用途, 请遵守当地互联网法律法规
- 请遵循 "不涉及政治, 不涉及宗教, 不涉及黄赌毒" 三不原则

## 鸣谢

- [ImmortalWrt](https://github.com/immortalwrt)
- [coolsnowwolf](https://github.com/coolsnowwolf)
- [P3TERX](https://github.com/P3TERX)
- [Flippy](https://github.com/unifreq)
- [kiddin9](https://github.com/kiddin9)
- [Ophub](https://github.com/ophub)
- [SuLingGG](https://github.com/SuLingGG)
- [haibo](https://github.com/haiibo)
- [hanwckf](https://github.com/hanwckf)
- [kenzok8](https://github.com/kenzok8)

## 文档与协作规范

- 文档分工: `README.md` 面向使用说明, [AGENTS.md](./AGENTS.md) 面向贡献者与 agent 规则, 扩展参考按需放入 `docs/`
- 版式与语言风格由 `tb` 和各仓门禁检查, 提交信息使用英文 Conventional Commits `type(scope): subject`, 初始提交使用 `init: subject`, 均为单行无 `body`
