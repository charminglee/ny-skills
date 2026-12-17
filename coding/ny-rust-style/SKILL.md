---
name: ny-rust-style
description: 编写、修改或审查 Rust 源码，以及配置 rustfmt 时使用。按随附的 Rust 2024 格式规范处理导入、缩进、换行、字段对齐、注释和宏，并区分 Nightly 完整检查与 Stable 部分检查。
---

# Rust 代码风格

以随附的 [rustfmt.toml](assets/rustfmt.toml) 为准。编写代码时按配置排版。若项目没有 `rustfmt.toml`，则将该模板复制到项目或工作区根目录。若已有 `rustfmt.toml` 或 `.rustfmt.toml`，先核对差异，按任务范围合并并保留项目特有设置。不要为格式化修改 `Cargo.toml` 的语言版本。

## 编写与审查

- 使用 4 个空格缩进、CRLF 换行和 120 列目标行宽。函数调用、链式调用、数组等的单行阈值由 `Default` 随行宽计算。
- 导入按标准库、外部依赖、项目内部模块分组。同模块合并，过长时每行一个名称。关联类型和常量排在方法前面。
- 结构体字段按 12 列差值阈值对齐，枚举判别值按 20 列名称长度阈值对齐。类型约束中的 `+` 和关联类型绑定的 `=` 两侧不留空格。
- 保留手写注释的断行和宏定义的展开内容。格式化宏匹配规则、可解析的宏调用和文档注释里的 Rust 代码块。文档代码块行宽为 100 列。

## 验证格式

完整检查使用 Nightly rustfmt。将下例中的配置路径替换为相对本技能目录解析出的绝对路径，源码路径替换为本次目标文件。单文件检查跳过子模块，避免扩大范围。

```powershell
rustfmt +nightly --check --config-path "<技能目录>/assets/rustfmt.toml" --config skip_children=true "src/lib.rs"
```

项目已采用该配置且需要检查整个包时，运行 `cargo +nightly fmt -p <包名> --check`。只在任务涉及的范围内应用格式化，核对差异，保留其他改动。格式化后再运行一次 `--check`。若原先挤在一行的代码展开后仍缺少空行，可再格式化一次并复查。

仅有 Stable 时，说明它会忽略 Nightly 专属选项，并按模板人工复核这些规则。
