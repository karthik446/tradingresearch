# Hints: w9l3.2

## Hint 1

Draw the evening from the code, not from memory. The daily step's dataclass of steps lists them in the order they run;
keep the ones that are also commands, then add the two commands that read what the evening wrote. For each box, open
the command's file under the commands folder and follow what its handler calls to the module that does the work. A
module named after the command may not exist, and the command's own file is not the box. For a part,
check the ADR folder: the numbers have gaps.

## Hint 2

The provider keys are a mapping in the providers package; copy every entry, not only the one you use. The judge's model
is named in the evals module, and only one provider serves it. A command is free when, typed with no option, its
handler never builds a provider: a branch that runs only behind an option left off does not count. A paid command is
free only with a dry-run flag it really accepts, so check its help, and a command with its dry run counts once. For
orders, search the package for an order endpoint.
