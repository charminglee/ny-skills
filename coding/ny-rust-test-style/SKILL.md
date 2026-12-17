---
name: ny-rust-test-style
description: 编写、迁移或审查 Rust 测试时使用。按包集中管理单元测试、测试辅助代码与集成测试，保留私有接口和测试隔离，并检查 Rust 源码中散落或未注册的测试文件。
---

# Rust 测试组织规范

## 决定存放位置

- 单元测试放在所属包的 `src/tests/`，按源码模块路径分类。例如 `src/config.rs` 对应 `src/tests/config.rs`，`src/features/library/mod.rs` 对应 `src/tests/features/library.rs`。
- 一个模块有多组场景时，用 `src/tests/模块路径/mod.rs` 注册各场景子模块，共用初始化逻辑留在该入口或同目录的辅助模块。跨组复用的测试数据与构造代码也留在 `src/tests/`，按实际需要拆分。
- 只依赖公开接口的集成测试放在包级 `tests/`。同一套件有多个文件时，用 `tests/套件名/main.rs` 注册子模块。共享辅助代码放在 `tests/common/mod.rs`，避免生成独立测试目标。
- 工作区级检查放在有根包的工作区根目录 `tests/`。纯虚拟工作区没有根包，选择现有成员包承载集成测试，或直接运行下方独立检查器。
- 临时验证文件放在工作区根目录 `.tmp/`。不在业务文件中内联测试，不在业务目录旁另建 `tests.rs`、`*_tests.rs` 或局部 `tests/`。

## 保留模块归属

需要访问私有实现时，在原模块声明测试子模块，文件路径相对于声明所在文件的目录。例如在 `src/app/shell.rs` 中写入以下声明。

```rust
#[cfg(test)]
#[path = "../tests/app/shell/mod.rs"]
mod tests;
```

测试入口可继续使用 `use super::*;`，并用 `mod navigation;` 等声明加载同目录文件。包根 `src/lib.rs` 或 `src/main.rs` 可直接用 `#[cfg(test)] mod tests;` 加载 `src/tests/mod.rs`。同一文件只注册一次。不要为了迁移放宽私有接口。

保留必要的 `cfg!(test)`、`#[cfg(not(test))]` 和测试替身。集成测试引用的业务库通常不启用 `cfg(test)`，转换前核对服务启动、网络、配置读写和测试数据隔离。在 ModStudio 中禁止启动背景服务，管道测试使用内存流。

## 检查与验收

[检查器](scripts/test_layout.py) 只需 Python 3.11 或更高版本的标准库，无需安装 Rust、Cargo 或第三方依赖。参数可为单个 `.rs` 文件、包目录、工作区根目录或没有清单的源码目录。省略路径时检查当前目录。

```powershell
python -I -X utf8 "E:\Projects\ny-skills\coding\ny-rust-test-style\scripts\test_layout.py" .
```

检查器读取工作区显式成员和排除列表，检查各包的 `src/`、构建脚本及自定义库和二进制入口。发现测试属性、内联测试模块、零散文件、越界模块路径或未注册的测试文件时，输出位置并返回非零退出码。独立文件只做文件级检查。脚本按源码文本识别常见 Rust 写法，跳过注释和字符串，不展开宏、不解析全部条件编译分支。

项目已有自动检查时继续保留。迁移前后用相同特性和目标运行 `cargo test --workspace -- --list`，按包、测试函数名和数量对照，核对模块路径变化及忽略状态。按项目要求运行实际测试和格式检查。在 ModStudio 提交前运行 `cargo test --workspace --locked`，区分目录检查、自动测试和实际业务回归结果。
