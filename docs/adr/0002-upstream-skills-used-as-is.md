# 上流のスキルはピン留めした submodule から供給し、すべてそのまま使う

**上流**（mattpocock/skills）は `vendor/mattpocock-skills` に submodule として置き、コミットをピン留めして手を入れない。install-skills はこれを dotfiles-ai 自身の言語版と並ぶ**供給元**として扱い、上流の plugin.json に載ったスキルを除外なしですべてインストールする。ask-matt、implement、implement-spec を含め、上流のスキルはそのまま使い、呼び先の tdd と code-review も上流のものになる。プラグインは使わない。プラグインは Claude にしか届かず、Cursor へ同じスキルを届けられないうえ、同じスキルが素の名前と `mattpocock-skills:` 付きの名前で二重に並ぶからである。

testing は削除する。testing が持っていた制約のうち、手順と知識を除く5行は change-discipline に移し、常に読まれるルールとして効かせる。手順と知識は上流の tdd に任せる。

## Considered Options

- **プラグインのみ**: Cursor に届かない。呼び先の名前に名前空間が付き、Cursor 側と揃わない
- **上流の規律系スキルを dotfiles-ai に写して保守する**（これまでのやり方）: 上流の改善を手で追い続けることになり、どれが写しかが曖昧になった。code-review、diagnosing-bugs、research、prototype、grilling、grill-me、writing-for-agents の写しは削除した
- **編成スキルのコピー（ask-matt を ask-craft に改名するなど）**: 取り下げた。コピーと testing の合成は、実際に使って不足を観測する前に維持する設計であり、ピンを上げるたびに書き換えを反映する継続コストが見込まれた。まず上流のまま使い、不足を観測した時点でラッパーを作るか、上流へ issue を上げる方針に改める
- **testing を残して tdd を呼ぶ合成**: 取り下げた。理由は上と同じ

## Consequences

- 名前の規則: 自前のスキルが上流と同名になったら自前側を改名する。同名のまま並べると install-skills がエラーで止まる
- ピンを上げる手順: submodule を更新 → plugin.json の差分と上流の変更を読み、自分のスキルと同名になるものがないか確かめる → `install-skills --check` を通す → 1コミットにまとめる

### code-review の再帰ガード

上流の code-review にはガードが無い。上流を編集しないので、第1段として change-discipline の「レビュー」節に2行を置く: 終了条件のないレビューの循環（2026-11-25 に自環境で観測）と、code-review のサブエージェントが code-review を起動すること（上流で報告あり。自環境では未観測）を禁じる。

ルールがサブエージェントに届く保証は無い。そこで、ルールをインストールし終えた状態で次の試行を行い、結果を `.scratch/` の issue に残す。implement が code-review まで通る、コード変更を伴う小さな同じチケットを、使い捨てブランチと新しいセッションで3回回す。サブエージェントの transcript を grep して code-review の Skill 呼び出しを確かめ、各回のサブエージェント総数も記録する。

1回でも観測されたら第2段に進む: code-review のコピーを別名で `skills.ja` に置き、brief ガードを入れ、呼び先をそれに切り替える（上流の code-review は直接使う人のために残す）。この場合は本 ADR の訂正が要る。3回とも観測されなければ第1段で当面は足りるとし、この条件は残す。
