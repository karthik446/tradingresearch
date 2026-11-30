# Hints: w7l1.1

## Hint 1

Two things make the registry see the class: the decorator the chapter's shipped rules use, and the four class
attributes the decorator reads, with the stage and action the test names. Nothing registers a rule by itself, and a
rule the registry does not hold is one `tr exp run` cannot name. Put the decorator on InstructionShaped, not on
PatternRule: the base class has no id, and the registry refuses the same id twice.

## Hint 2

The check is a loop over the named patterns: collect the names whose pattern is found anywhere in the text, not only
at its start, and build the detail from the row's kind and those names alone. The override pattern has two parts, an
address and an order: something that marks the start of an order to the reader (a sentence start, a "please", a "you")
and then one of the five verbs, a few words, and one of the nouns for the rules. Without the address, the regulator
headline and the product headline in the clean list hit too; look at the fragments the file already defines.
