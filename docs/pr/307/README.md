# test.yml の uv の依存のキャッシュを、setup-uv による uv のキャッシュのみに変更する

## 概要

`.github/workflows/test.yml` の依存のキャッシュを、`.venv` を含まない構成に変更し、変更後の規約に合わせる。

## 背景

[Issue #306](https://github.com/shuhei1101/rule-inject/issues/306) の要望。
[knowledge#836](https://github.com/shuhei1101/knowledge/pull/836) で、規約『Git フックと CI で動かすもの』（`dev-hook-ci-scope`）の `cache-01` が、`.venv` をキャッシュしない決まりに変わった。
現在の `test.yml` は、[PR #273](https://github.com/shuhei1101/rule-inject/pull/273) で変更前の規約に合わせて作成したもので、`.venv` もキャッシュしている。

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | workflow と E2E テストの計画書 |
