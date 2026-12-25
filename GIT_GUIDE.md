# Git 基本操作｜每天三步上传

## 先记住四个位置

```
工作区(你改的文件)  --git add-->  暂存区(待提交清单)  --git commit-->  本地仓库(历史记录)  --git push-->  GitHub
```

- **工作区**：VS Code 里正在编辑的文件，改了还没登记
- **暂存区**：`git add` 之后，相当于「勾选要打包的文件」
- **本地仓库**：`git commit` 之后，生成一条带说明的历史快照
- **远程仓库**：`git push` 之后，同步到 GitHub

## 每天固定三步（在仓库根目录执行）

先确认自己在仓库里：

```bash
cd C:/Users/18462/Desktop/春招实习/ai-interview
```

**第 1 步：看改了什么**

```bash
git status
```

红色 = 改了但没登记；绿色 = 已登记待提交。

**第 2 步：登记 + 打包**

```bash
git add .
git commit -m "day03: 列表切片与列表生成式"
```

- `git add .` 登记当前目录所有改动（`.gitignore` 里的跳过，比如 `exercises/scratch.py`）
- `-m` 后面是本次提交的说明，写清「第几天 + 干了什么」

**第 3 步：上传 GitHub**

```bash
git push origin main
```

只要出现 `main -> main` 就是成功了。

## 每日 md 怎么生成

不需要任何工具「生成」，就是复制模板改名字：

```bash
cp notes/TEMPLATE.md notes/D03.md
```

然后用 VS Code 打开 `notes/D03.md` 填空，再执行上面三步即可。

提交记录里通常同时带上当天代码和笔记：

```bash
git add exercises/ notes/D03.md blog/Day3-xxx.md
git commit -m "day03: slicing + list comprehensions"
git push origin main
```

## 其他常用命令

| 命令 | 作用 |
|---|---|
| `git log --oneline` | 看提交历史（一行一条） |
| `git diff 文件名` | 看某个文件具体改了哪几行 |
| `git pull origin main` | 从 GitHub 拉回最新（换电脑或别人改过时） |
| `git status -s` | 精简版状态 |

## 常见报错

- `fatal: not a git repository` → 不在仓库目录，先 `cd` 到 `ai-interview`
- `nothing to commit, working tree clean` → 没有改动可提交，或忘了先改文件
- `Failed to connect to github.com port 443` → 网络波动，代码已安全存在本地，过会儿重跑 `git push`
- `Please tell me who you are` → 首次使用要配置身份：
  ```bash
  git config --global user.name "Hagains"
  git config --global user.email "你的邮箱"
  ```

## 红线

涉密项目的真实文档、数据、代码**绝对不要** `git add` 进这个公开仓库，也不要推到任何远程仓库。这里只放脱敏后的学习笔记和练习。
