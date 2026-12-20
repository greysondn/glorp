---
description: Where they go and what they hold.
---

# Doc comments

**Built for `.glorp` files**, on a module, a function, a struct, a field and a
class. Map entries (YAML) and the generator are deferred by the author. What
is built:

- The lexer reads `"""..."""` as one `DOC` token, over lines, raw: no
  escapes, so a backslash is an error, and it closes at the first three
  quotes. A single quoted string is still one line.
- The parser takes it as the module's doc if it is the first thing in the
  file (once, before imports), or as a function's if it is the first thing
  in the body, and refuses it anywhere else, in an `if` or `while` too.
  A function of only a doc comment has an empty body.
- The tree keeps it in `doc` on `AST` and `ASTFunctionDef` (`set_doc`),
  cleaned: dedented as Python's `inspect.cleandoc` does, blank lines at
  the ends dropped, no space at a line's end, nothing left is an error,
  and it may not hold three quotes together, a backslash or a character the
  lexer refuses. **It is not part of `meaning()`**: a change to a doc
  comment changes no code.
- The printer writes one layout, whatever the source had: the quotes each
  on a line of their own, the text between, indented as the body is, blank
  lines empty. A module's is followed by a blank line.
- Lowering (MIPS I and 65816) and translation carry a function's doc to the
  function they make. Inlining changes a function in place, so it keeps its
  own; an inline function's doc is dropped with it.

The wanted text:

**Wanted.** Triple quoted doc comments, as in Python, with one right way.

- A doc comment is a `"""..."""` string that is the first statement of a
  module, function, struct or class. `#` stays for ordinary comments, which
  are dropped.
- The parser keeps the string on the node, instead of throwing it away.
  The printer writes it back where it was, so a file round trips.
- One layout inside it: a summary line, a blank line, a description, then
  `Args:`, `Returns:`, `Raises:` in that order. The coding standard
  (`claude_standards/coding-standards`) uses the same layout for Python, so
  one habit serves both.
- **Open:** what a doc comment on a map entry (a variable, a `site`) looks
  like, since those are in YAML and not in the language.
