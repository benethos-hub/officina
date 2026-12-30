# Rules on structure for a project that has none

The rules of the project come first: a document on its structure, its files with instructions, a test that checks imports. Use the rules below only where the project says nothing. A finding that rests on them is a proposal with its reason, since the project never agreed to them. They hold for any language.

## Layers

```text
 top      input and output: requests, pages, commands. Knows who calls.
 middle   decides: rules, rights, the order of work. Knows neither transport nor storage.
 bottom   reads and writes: storage, files, other systems. Decides nothing.
```

- Imports point down only.
- Settings, errors and small functions that every layer uses depend on no layer.
- One place puts the parts together. It chooses from the settings which part is used, and hands it in. Tests put in their stand-ins at the same place.
- Nothing below the top knows a status code or an error of the web framework.
- A right is checked in one place. A check at each entrance is built twice, and one of the two falls behind.

## Packages

- A package is cut by its subject, such as `accounts`, and not by a pattern, such as `services`.
- Its name says what it is about.
- Others use what it exports and no module inside of it. So its modules can change without them.
- There are no circles. What two packages need goes below both, or is handed in.

## Where something belongs

| What is added | Where it goes |
|---|---|
| a request, a page, a command | the top, one module for each subject |
| a decision, a rule, a right | the middle, in the package of its subject |
| a stored record | the bottom, behind an interface |
| a connection to another system | the bottom, behind an interface |
| a library | one module that wraps it and speaks in the types and errors of the project |
| a setting | the central settings, with its default |
| a function that one layer needs | that layer, beside its caller |
| a function that every layer needs | the shared part, only when it reads nothing and keeps nothing |

## Libraries

- Each library is imported in one module, or in one package when it is a framework.
- The code depends on an interface of the project. The types and errors of a library stay behind the module that wraps it.
- To change one technology should mean to write one module anew. When it touches several layers, the border is in the wrong place. That is a finding.

## Values

- What crosses a border has a declared form and is checked where it comes in.
- A value does not change after it was made. It is a record with named fields and no loose dictionary.
- Nobody takes the id of something apart.
- A secret is wrapped when it is read, so that nothing prints it by mistake.

## Rules that a test holds

When a project agrees to a rule, propose a test for it: the direction of the imports, the place of a library, no circles, a limit for the size of a module.
