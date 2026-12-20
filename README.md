# 昆仑触摸屏报警表生成器

一个免费的 Windows 桌面工具，从项目报警头文件生成或更新 `baojin.xml`，适用于昆仑触摸屏报警表维护。

[下载最新版本](https://github.com/xzh-sx-git/touchscreen-alarm-table/releases/latest)

## 功能

- 自动搜索项目中的报警头文件和 `iodefine.h`。
- 识别报警编号、文字与轴信息。
- 首次生成或更新已有 XML。
- 支持轴报警自动补充、冲突比较和孤儿条目检查。
- 支持预览、备份和无人值守命令。

完整参数和场景说明见 [说明.md](说明.md)。

## 下载与使用

1. 打开 [最新 Release](https://github.com/xzh-sx-git/touchscreen-alarm-table/releases/latest)。
2. 下载名称以 `touchscreen-alarm-table-` 开头的 Windows EXE。
3. 选择项目目录和输出位置后执行检查或生成。

程序无需登录、授权文件或联网。首次运行可能出现 Windows SmartScreen 提示，可核对 Release 中提供的 SHA-256。

## 从源码运行

需要 Windows 和 Python 3.9 及以上版本。

```powershell
python -m pip install -r requirements.txt
python gui.py
```

## 构建 EXE

```powershell
python -m pip install -r requirements-build.txt
python build_exe.py
```

输出位于 `dist/`，该目录不会提交到 Git。

## 开源与隐私

- 本项目采用 [Apache License 2.0](LICENSE)。
- 所有解析都在本机完成。
- 程序不包含授权锁、个人水印、账号、广告、遥测或网络请求。

## 参与贡献

测试数据应脱敏。请勿提交客户项目、完整报警表、授权文件或私钥。
