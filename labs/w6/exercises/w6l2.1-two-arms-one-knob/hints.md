# Hints: w6l2.1

## Hint 1

Look at how week 5's ablation config wrote its arms: an array of tables, one per arm, each with a name and a prompt.
The two arms here ask the same prompt, analyze-3, of the model set at the top of the file; the only thing that differs
is a sub-table on one of them. The chapter's section 3 shows that sub-table with its three keys.

## Hint 2

The retrieval table belongs to one arm, so it is written as that arm's sub-table, after the arm's own keys. The
index is the digest from the stub's comment, copied whole with its prefix; a shortened digest or another k is a
different experiment. When the file loads, observe shows what each arm sends against the recorded request.
