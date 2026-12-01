# 上流のスキルはピン留めした submodule から供給し、コピーは編成スキルだけにする

**上流**（mattpocock/skills）は `vendor/mattpocock-skills` に submodule として置き、コミットをピン留めして手を入れない。install-skills はこれを dotfiles-ai 自身の言語版と並ぶ**供給元**として扱う。プラグインは使わない。プラグインは Claude にしか届かず、Cursor へ同じスキルを届けられないうえ、同じスキルが素の名前と `mattpocock-skills:` 付きの名前で二重に並ぶからである。コピーしない上流のスキルは、そのまま使う。**コピー**を作るのは**編成スキル**だけで、上流の元スキルは除外リストで入れない。

## Considered Options

- **プラグインのみ**: Cursor に届かない。呼び先の名前に名前空間が付き、Cursor 側と揃わない
- **上流の規律系スキルを dotfiles-ai に写して保守する**（これまでのやり方）: 上流の改善を手で追い続けることになり、どれが写しかが曖昧になった。code-review、diagnosing-bugs、research、prototype、grilling、grill-me、writing-for-agents の写しは削除した

## Consequences

- 名前の規則: 自前のスキルが上流と同名になったら自前側を改名する。編成スキルのコピーは同名のまま置き、元スキルは除外する。例外は人名を含む ask-matt で、コピーは ask-craft とする
- 各コピーは `basis.md` に、上流でのパス、commit、書き換えの一覧（呼び先の置き換え表と、それ以外の意図的な変更）を持つ。コピーの原稿は `skills.ja` に置く。上流は英語なのでテキストの diff では対応が取れないため
- ピンを上げる手順: submodule を更新 → 編成スキルの上流側の差分と plugin.json の差分を、各 `basis.md` の書き換え一覧と照らして読む → コピーと `basis.md` に反映 → `install-skills --check` を通す → 1コミットにまとめる
- testing は tdd と重なる手順だけを外して tdd を呼び、testing 独自の内容は残す。依存は testing → tdd の一方向

### code-review の再帰ガード

上流の code-review にはガードが無い。上流を編集しないので、第1段として change-discipline の「レビュー」節に2行を置く: 終了条件のないレビューの循環（2026-11-25 に自環境で観測）と、code-review のサブエージェントが code-review を起動すること（上流で報告あり。自環境では未観測）を禁じる。

ルールがサブエージェントに届く保証は無い。そこで、ルールをインストールし終えた状態で次の試行を行い、結果を `.scratch/` の issue に残す。implement が code-review まで通る、コード変更を伴う小さな同じチケットを、使い捨てブランチと新しいセッションで3回回す。サブエージェントの transcript を grep して code-review の Skill 呼び出しを確かめ、各回のサブエージェント総数も記録する。

1回でも観測されたら第2段に進む: code-review のコピーを別名で `skills.ja` に置き、brief ガードを入れ、編成スキルのコピーの呼び先をそれに切り替える（上流の code-review は直接使う人のために残す）。3回とも観測されなければ第1段で当面は足りるとし、この条件は残す。
