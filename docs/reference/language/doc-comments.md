---
description: Where they go and what they hold.
---

# Doc comments

A doc comment is text in triple quotes that documents the thing it is in. A `#` comment is dropped; a doc comment is kept.

```mermaid
railroad-ebnf
title "Doc comment"

doc_comment = '"""' { character } '"""' ;
```

It goes in one of four places:

| Documents | Goes |
| --- | --- |
| a module | first in the file, before imports |
| a function or method | first in the body |
| a class | first in the body |
| a field | on the line after the field |

Anywhere else is an error, including inside an `if` or a loop, and after a variable, a constant or a static.

```glorp
"""
Sound.
"""

class Channel:
    """
    One sound channel.
    """

    duty:UInt8 = 0
    """
    Pulse width.
    """

def quiet():
    """
    Stop every channel.
    """
    pass
```

The text is raw. A backslash is an error, it cannot hold three quotes together, and it cannot be empty.

Write a summary line, a blank line, a description, then `Args:`, `Returns:` and `Raises:` in that order. The parser does not check the layout. [Why this one?](../../why/language-data.md#why-are-doc-comments-laid-out-like-pythons)

## What happens to it

- The printer writes the quotes on lines of their own and indents the text with the body, whatever the source did. Indentation common to the lines and blank lines at the ends are dropped.
- It is not part of what the code means. Changing one changes no built byte.
- Lowering and translation carry a function's doc comment to the function they make. An inline function's is dropped with it.

An entry of the project files takes a `doc` key, written the same way: a variable, a function, a [class](../files/classes.md), its fields and its methods.
