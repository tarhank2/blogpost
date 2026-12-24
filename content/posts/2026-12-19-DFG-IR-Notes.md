---
title: DFG IR Notes
date: 2026-12-12
summary: DFG IR Notes on SSA / DFG
tags:
  - ssa
  - dfg
  - javascriptcore
---
These notes cover the fundamentals of the DFG and its IR:

- **DFG JIT pipeline:** bytecode → DFG graph → phases → optimized machine code. Store-barrier insertion is one of the DFG phases (`performFastStoreBarrierInsertion` / `performGlobalStoreBarrierInsertion`).
- **DFG IR nodes and edges:** `Node`, `Edge`, use kinds (`CellUse`, `KnownCellUse`, `UntypedUse`), and operations like `NewObject`, `PutByOffset`, `Phi` and `Upsilon`.
- **SSA form:** values are defined once and definitions dominate their uses; why `@b` can still be referenced directly in BB#3 even though a `Phi` merged it.
- **CPS vs SSA / Fast vs Global phase mode:** Fast assumes the non-SSA CPS conventions. Global assumes SSA and does a fixpoint analysis at block boundaries.
- **Upsilon / Phi semantics:** an `Upsilon` is the assignment into a `Phi`, carried by an edge. A `Phi` is a join node that selects the incoming value from the predecessor actually taken.

## 1. DFG basics

### 1.1 Nodes and edges

- A node (`DFGNode.h`) describes an operation or a value.
- An edge (`DFGEdge.h`) contains a pointer from one node to another.

As the code below shows, a node can have up to 3 children (edges to other nodes), or link to a variable-length set of them.

```cpp
// DFGNode.h
class Node {
	// References to up to 3 children, or links to a variable length set of children.
	AdjacencyList children;
};

// DFGAdjacencyList.h
class AdjacencyList {
public:
// ...
private:
    Edge m_words[Size];
};

// DFGEdge.h
class Edge {
	Node* m_node;

    // On 64-bit this holds both the pointer and the use kind, while on 32-bit
    // this just holds the use kind. In both cases this may be hijacked by
    // AdjacencyList for storing firstChild and numChildren.
    uintptr_t m_encodedWord;
}
```

### 1.2 Edge encoding and use kinds

An edge also has an encoded word. It contains both `m_node` (I guess for ease of access) and the `UseKind`:

```cpp
static uintptr_t makeWord(Node* node, UseKind useKind, ProofStatus proofStatus, KillStatus killStatus)
```

```cpp
enum UseKind : uint8_t {
    // The DFG has 3 representations of values used:

    // 1. The JSValue representation ...
    UntypedUse, 
    // ...
	
    // 2. Double
    Double, 
    // ...
	
	// 3. The Int52 representation for an unboxed integer valu
	UntypedUse
};
```

### 1.3 Basic blocks

A basic block is just a collection of nodes that describes a linear flow of execution:

```cpp
// DFGBasicBlock.h
class BasicBlock {
    BlockNodeList m_nodes;
};
```

## 2. Graph forms and pipeline

`GraphForm` (`Source/JavaScriptCore/dfg/DFGCommon.h:159`):

- `LoadStore`: unlinked local ops, childless `Phi`s, implicit dataflow.
- `ThreadedCPS`: explicit local-state links via `GetLocal`/`SetLocal`/variable `Phi`s; `variablesAtHead`/`variablesAtTail` are block summaries.
- `SSA`: value-based `Phi` + `Upsilon`; used only on the FTL path before lowering to B3.

Pipeline:

```text
bytecode parsing → LoadStore → CPSRethreading → ThreadedCPS
                                      ↓ (FTL only)
                              SSAConversion → SSA → SSALowering → B3 → machine code
```

Plain DFG JIT (`SpeculativeJIT`) compiles from `ThreadedCPS`; it never enters SSA.

## 3. LoadStore

### 3.1 Local operations

Nodes:

- `GetLocal(Local x)`: reads `x`; produces a value (`NodeResultJS`). Has **no** child pointing to a defining write.
- `SetLocal(Local x, @v)`: writes `@v`; produces no value; `@v` is its child.
- `SetArgumentDefinitely/Maybe`: initializes arguments in the root block.
- `Flush(Local x, …)`: marks `x`'s current value must be on the stack at this point for OSR exits.
- `PhantomLocal(Local x)`: keeps `x`'s current value live for analysis/OSR without a real read.
- `Phi`: may exist, normally no children (`Graph::dethread()` resets them).

### 3.2 Example

```js
var x = 1;
return x + x;
```

```text
BB0:
  @one: JSConstant(Int32:1)
  @s:   SetLocal(Local x, @one)
  @g1:  GetLocal(Local x)     // no link to @s
  @g2:  GetLocal(Local x)     // duplicate allowed
  @r:   ArithAdd(@g1, @g2)
  Return(@r)
```

### 3.3 Rules and limitations

Rules:

- Dataflow between `SetLocal` and `GetLocal` is implicit (only via the local's identity / `VariableAccessData`).
- Multiple `GetLocal`/`SetLocal` for the same local in one block are legal.
- `variablesAtHead[operand]` is the only meaningful liveness summary: which locals/args/tmps are live at block entry. `variablesAtTail` is not maintained as a threaded summary in LoadStore.
- CFG transforms (`CFGSimplification`, `CriticalEdgeBreaking`) only have to preserve `variablesAtHead`; local ops don't need relinking.
- Limitations: reaching definitions must be computed by analysis; duplicates and multiple writes obscure optimization; register allocation/codegen need explicit def-use and live ranges, so `SpeculativeJIT` doesn't compile LoadStore directly.
- `Graph::dethread()` resets block `Phi` children and sets `m_form = LoadStore`.

## 4. ThreadedCPS

### 4.1 State and access nodes

Local state is threaded explicitly:

- **State (variable) nodes**: `SetLocal`, `SetArgumentDefinitely/Maybe`, `Phi`. They represent the current value of a local/arg/tmp; they produce no JS value.
- **Access/use nodes**: `GetLocal`, `Flush`, `PhantomLocal`; their `child1` points at the current state node. `GetLocal` also produces a value.
- Variable `Phi` has children = predecessor tail state nodes; it merges incoming local states. It has no result (`Phi` flags are 0 in ThreadedCPS).
- `variablesAtHead[x]`: state node representing `x` at block entry.
- `variablesAtTail[x]`: last variable-access/state node for `x` in the block (state leaving the block).

`Flush`/`PhantomLocal` after an existing access do **not** override the tail.

### 4.2 Why thread the locals

CPS has a more primitive form called LoadStore. It is the simplest graph form, and it just uses `GetLocal`/`SetLocal` blindly. The problem comes when you want to do control flow analysis, for example to understand the types: each time, you would have to iterate through the instructions to find out which `SetLocal` set a given local, which gets complicated.

```
Block 1:   D@30: SetLocal(D@28, loc5)
           D@32: ArithAdd(D@28, 1)

Block 2:   D@36: SetLocal(D@34, loc5)

Block 3:   Phi Nodes: D@48<loc5> -> D@30, D@36
           D@38: GetLocal(D@48, loc5)
```

In this example, finding it is very easy. `GetLocal` now has two parameters, and the extra child parameter points to the nodes that set the local.

But what happens if we decide that block 2 needs to go away? We have to rebuild the `Phi` nodes. The same is true if, for example, another `SetLocal` is added. Recreating these links is expensive, so we only do it if the function is eventually called enough times, that is, when it enters ThreadedCPS.

### 4.3 Branch join

```js
function f(c, a, b) {
  var x = a;
  if (c)
    x = b + 1;
  return x;
}
```

```text
Block #0:
  Vars before: x dead
  @s1 = SetLocal(Local x, @a)
  Branch(@c) -> #1, #2
  Vars after: x -> @s1

Block #1:
  Vars before: x dead (overwritten before use)
  @t = ValueAdd(@b, @one)
  @s2 = SetLocal(Local x, @t)
  Jump -> #2
  Vars after: x -> @s2

Block #2:
  Vars before: x -> @phi
  @phi = Phi(@s1, @s2)            // children = predecessor tails
  @g = GetLocal(Local x) [child -> @phi]
  Return(@g)
  Vars after: x -> @g
```

`Return(@phi)` is invalid here because `Phi` produces no value in ThreadedCPS; a `GetLocal` emits the actual read.

### 4.4 Loop

```js
function sum() {
  var i = 0, s = 0;
  while (i < 10) { s += i; i++; }
  return s;
}
```

```text
Block #0:
  @zero = JSConstant(Int32:0)
  @si0 = SetLocal(Local i, @zero)
  @ss0 = SetLocal(Local s, @zero)
  Jump -> #1
  Vars after: i -> @si0, s -> @ss0

Block #1:
  Vars before: i -> @iphi, s -> @sphi
  @iphi = Phi(@si0, @si1)          // entry + backedge tails
  @sphi = Phi(@ss0, @ss1)
  @gi = GetLocal(Local i) [child -> @iphi]
  @ten = JSConstant(Int32:10)
  @cond = CompareLess(@gi, @ten, Int32)
  Branch(@cond) -> #2, #3
  Vars after: i -> @gi, s -> @sphi

Block #2:
  Vars before: i -> @iphi2, s -> @sphi2
  @gi2 = GetLocal(Local i) [child -> @iphi2]
  @gs = GetLocal(Local s) [child -> @sphi2]
  @one = JSConstant(Int32:1)
  @s1 = ArithAdd(@gs, @gi2)
  @i1 = ArithAdd(@gi2, @one)
  @ss1 = SetLocal(Local s, @s1)
  @si1 = SetLocal(Local i, @i1)
  Jump -> #1
  Vars after: i -> @si1, s -> @ss1

Block #3:
  Vars before: s -> ...
  @gs2 = GetLocal(Local s) [child -> ...]
  Return(@gs2)
```

(Head `Phi`s in #1 and #2 follow the canonical block-entry rule described in §4.6; exact intermediate `Phi`s are omitted for brevity.)

### 4.5 Flush/PhantomLocal

```text
BB1:
  @v:  JSConstant(7)
  @s1: SetLocal(Local x, @v)
  @f:  Flush(Local x) [child -> @s1]
  @ph: PhantomLocal(Local x) [child -> @s1]
  Jump -> BB2
```

`tail[x] = @s1`, not `@f` or `@ph`.

### 4.6 CPS rethreading

`CPSRethreadingPhase::run()` (`Source/JavaScriptCore/dfg/DFGCPSRethreadingPhase.cpp:45`) converts LoadStore (or a stale edited graph) to ThreadedCPS.

#### Process

1. If already `ThreadedCPS`, return.
2. `freeUnnecessaryNodes()` (line 74):
    - clear `child1` of `GetLocal`/`Flush`/`PhantomLocal`;
    - convert `Phantom(SetLocal/Phi/SetArgument)` → `PhantomLocal`;
    - delete old block `Phi`s and useless `Phantom`s.
3. `canonicalizeLocalsInBlocks()` (line 389) → `canonicalizeLocalsInBlock()` (line 307), per block, walking nodes in order:
    - `SetLocal`/`SetArgument*`: `tail[operand] = node`.
    - `GetLocal` (line 159): look at current tail:
        - no tail → insert head `Phi`: `head[operand] = phi`, `GetLocal.child1 = phi`, `tail[operand] = GetLocal`.
        - tail is `GetLocal` → replace this node with that `GetLocal` (dedup).
        - tail is `SetLocal` → replace this node with `SetLocal`'s value child.
        - tail is `SetArgumentDefinitely` → link `child1`, `tail = node`.
        - tail is `Flush`/`PhantomLocal` → forward to its child; if it's a `Phi`, link and set `tail = node`.
    - `Flush`/`PhantomLocal` (line 232): link `child1` to current state node or head `Phi`; don't override existing tail; remove redundant `PhantomLocal(SetLocal)`.
4. `specialCaseArguments()` (line 397): root block's `variablesAtHead` = actual argument nodes.
5. `propagatePhis()` (line 413): worklist over head `Phi`s. For each predecessor:
    - take predecessor's tail state for that local;
    - if none, create a `Phi` there (pass-through);
    - if tail is `GetLocal`/`Flush`/`PhantomLocal`, use its `child1`;
    - attach as a child of the head `Phi` (chain extra Phis if more than 3 children).
6. `computeIsFlushed()` (line 516): clear `NodeIsFlushed`; from every `Flush`, walk back through `Phi` children and `SetLocal`/`SetArgument*`, marking nodes flushed.
7. Set `m_form = ThreadedCPS`.

#### Canonicalization examples

**Duplicate `GetLocal`:**

```text
before: @g1: GetLocal(x); @g2: GetLocal(x); @r: ArithAdd(@g1, @g2)
after:  @g1: GetLocal(x);                    @r: ArithAdd(@g1, @g1)
```

**`GetLocal` after `SetLocal` in same block:**

```text
before: @s: SetLocal(x, @one); @g: GetLocal(x); Return(@g)
after:  @s: SetLocal(x, @one);                   Return(@one)
```

`tail[x]` remains `@s`.

**First access is `GetLocal`:**

```text
before (pred tail[x] = @s0):
  @g: GetLocal(x)
after:
  @p: Phi(@s0)
  @g: GetLocal(x) [child -> @p]
```

`head[x] = @p`, `tail[x] = @g`.

**Flush links, doesn't change tail:**

```text
before: @s: SetLocal(x, @v); @f: Flush(x)
after:  @s: SetLocal(x, @v); @f: Flush(x) [child -> @s]
```

#### Phi propagation example

```text
BB0: @s1: SetLocal(x, 1)  -> BB2
BB1: @s2: SetLocal(x, 2)  -> BB2
BB2:
  @p: Phi()                // placeholder, head[x] = @p
  @g: GetLocal(x) [child -> @p]
```

Propagation:

- BB0 tail[x] = `@s1` → child `@s1`
- BB1 tail[x] = `@s2` → child `@s2`

Result: `@p: Phi(@s1, @s2)`.

Pass-through case: if a predecessor (BB2) has no access to `x` (`tail[x] = null`), propagation creates a `Phi` `@q` in BB2, sets its head/tail, adds `@q` as a child of `@p`, then processes `@q` from BB2's predecessor tails.

### 4.7 Phi placement

#### When a Phi is needed

A `Phi` is created when we need to merge values coming from different blocks and read the result later. So it is only needed if the answer to both of these questions is yes:

- Do different values meet here?
- Will anyone read the variable from here on?

#### Branch example

Here is an example that needs a `Phi`:

```
Block 0:   D@1: Branch(c)                  → block 1 or block 2

Block 1:   D@2: ArithMul(a, 2)
           D@3: SetLocal(D@2, loc1)        → block 3

Block 2:   D@4: ArithAdd(b, 7)
           D@5: SetLocal(D@4, loc1)        → block 3

Block 3:   D@6: GetLocal(loc1)
           D@7: ArithAdd(D@6, 1)
           D@8: Return(D@7)
```

After the conversion, it becomes:

```
Block 0:   D@1: Branch(c)                  → block 1 or block 2

Block 1:   D@2: ArithMul(a, 2)
           D@3: Upsilon(D@2, D@6)        → block 3

Block 2:   D@4: ArithAdd(b, 7)
           D@5: Upsilon(D@4, D@6)        → block 3

Block 3:   D@6: Phi()
           D@7: ArithAdd(D@6, 1)
           D@8: Return(D@7)
```

This case is pretty easy: you substitute the `GetLocal` with the `Phi`, remove each `SetLocal`, and put an `Upsilon` in its place.

#### Loop example

Things look a bit different when there is a loop. Take this example:

```
Block 1:   i = k
           s = 0             → block 2

Block 2:   if (i < n)        → block 3 or block 4

Block 3:   s = s + i
           i = i + 1         → block 2

Block 4:   return s
```

In SSA, this eventually becomes:

```
Block 1:   D@1: GetStack(k)
           D@2: JSConstant(0)
           D@3: Upsilon(D@1, ^D@5)
           D@4: Upsilon(D@2, ^D@6)         → block 2

Block 2:   D@5: Phi()                      // i
           D@6: Phi()                      // s
           D@7: CompareLess(D@5, n)
           D@8: Branch(D@7)                → block 3 or block 4

Block 3:   D@9:  ArithAdd(D@5, D@6)         // s + i
           D@10: ArithAdd(D@5, 1)          // i + 1
           D@11: Upsilon(D@10, ^D@5)
           D@12: Upsilon(D@9, ^D@6)        → block 2

Block 4:   D@13: Return( D@6 )
```

#### Propagating heads and tails

This is basically how the `Phi`s get created:

1. Scan the heads of all the blocks you jump into.
2. Copy them into your own head. If the block reads a variable that it didn't set first, add that variable to the head.
3. If the block sets a variable without referencing it before, remove that variable from the head.
4. Go up to the previous blocks and apply the same process.

When a block that was already marked clean leads into this one, mark it dirty and update its tail.
If the updated block is itself referenced by other blocks marked clean, push those blocks to the queue.

#### Nested merges

Take the following graph:

```
        Block 0:  x = 0,  if (c)
        /              \
   Block 1: if (d)      \
    /     \              \
Block 2    │              │
 x = 1     │              │
    \     /               │
   Block 3: print(x)      │
         \               /
          Block 4: return x
```

It would produce this:

```
Block 0:   D@1: JSConstant(0)
		   Upsilon(D@1, ^P2)
           Branch(c)               → block 1 or block 4

Block 1:   
           Upsilon(D@1, ^P1)
           Branch(d)               → block 2 or block 3

Block 2:   D@2: JSConstant(1)
           Upsilon(D@2, ^P1)
           Jump                    → block 3

Block 3:   P1: Phi()
           print(P1)
           Upsilon(P1, ^P2)
           Jump                    → block 4

Block 4:   P2: Phi()
           Return(P2)
```

There is a quick way to check the result: each `Phi` should have as many `Upsilon`s as its block has predecessors. Block 3 has two direct predecessors (1 and 2), and block 4 also has two (0 and 3).

#### Pruned SSA

SSA that skips unused `Phi`s is called **pruned SSA**. For example:

```
              Block 0:  if (c)
              /              \
   Block 1:  x = 1            Block 2:  x = 2
             y = 10                     y = 20
              \              /
              Block 3:  x = 7
						return x + y
```

Here, `x` is not live at the start of block 3: its incoming value is not needed, because `x = 7` assigns it at the beginning of the block. `y` is needed, so `y` gets a `Phi`.

### 4.8 CPS → SSA conversion

`DFGSSAConversionPhase` (`Source/JavaScriptCore/dfg/DFGSSAConversionPhase.cpp`), FTL only:

- `GetLocal` → removed; uses replaced by reaching SSA value (`valueForOperand`).
- `SetLocal` → `PutStack` if the node is marked `NodeIsFlushed`; otherwise removed.
- `Flush` → removed.
- `PhantomLocal` → `Phantom` of the reaching value.
- Old ThreadedCPS `Phi`s → deleted; `SSACalculator` creates new SSA `Phi`s (with result flags) and inserts `Upsilon`s just before predecessor terminals.
- When a `Phi` is inserted: `MovHint` + `PutStack` pair inserted for OSR/stack communication, plus `ExitOK` if block entry was `exitOK`.
- `MovHint` gets `KillStack` prepended and `exitOK` cleared.

#### Step 1: Record definitions

A `def` record states that, in this block, this variable has been set to this value. The compiler iterates over each IR node and writes a def at every `SetLocal`. If there are multiple defs for the same variable, only the last one is kept.

```cpp
// DFGSSAConversionPhase.cpp

class SSAConversionPhase : public Phase {

void run () {
	// ...
	
	// Must process the block in forward direction because we want to see the last
	// assignment for every local.
	for (unsigned nodeIndex = 0; nodeIndex < block->size(); ++nodeIndex)
```

For example, this program:

```dfg
Block 0:   D@1: JSConstant(0)
           D@2: SetLocal(D@1, loc1)
           D@3: ArithAdd(a, 1)
           D@4: SetLocal(D@3, loc2)
           D@5: SetLocal(D@3, loc1)
           D@6: Branch(c)                  → block 1 or block 2

Block 1:   D@7: ArithMul(b, 2)
           D@8: SetLocal(D@7, loc1)
           D@9: Jump                       → block 2

Block 2:   D@10: GetLocal(loc1)
           D@11: Return(D@10)
```

would record the following defs:

```dfg
# def: loc1 = D@3, loc2 = D@3
Block 0:   D@1: JSConstant(0)
           D@2: SetLocal(D@1, loc1)
           D@3: ArithAdd(a, 1)
           D@4: SetLocal(D@3, loc2)
           D@5: SetLocal(D@3, loc1)
           D@6: Branch(c)                  → block 1 or block 2

# def: loc1 = D@7
Block 1:   D@7: ArithMul(b, 2)
           D@8: SetLocal(D@7, loc1)
           D@9: Jump                       → block 2

# def: none
Block 2:   D@10: GetLocal(loc1)            
           D@11: Return(D@10)
```

These records are what we need to decide where the `Phi`s go.

#### Step 2: Decide on Phis

Deciding where to place the `Phi`s is pretty simple. Remember the exercise we did before (§4.7)? Follow these steps:

1. Identify all the blocks that have a `def` for a certain variable `x`.
2. Identify all the blocks that are directly reachable from those blocks without passing through other `def` blocks.
3. Check if the variable is live there. If not, skip it.
4. Otherwise, create a new `Phi` and record it as a new def for that block.

In the WebKit codebase, this is done by the `computePhis` function:

```cpp
// Decide where Phis are to be inserted. This creates the Phi's but doesn't insert them
// yet. We will later know where to insert based on where SSACalculator tells us to.
calculator.computePhis(
	[&] (SSACalculator::Variable* ssaVariable, BasicBlock* block) -> Node* {
		VariableAccessData* variable = m_variableForSSAIndex[ssaVariable->index()];
		
		// Prune by liveness. This doesn't buy us much other than compile times.
		Node* headNode = block->variablesAtHead.operand(variable->operand());
		if (!headNode)
			return nullptr;

		// There is the possibiltiy of "rebirths". The SSA calculator will already prune
		// rebirths for the same VariableAccessData. But it will not be able to prune
		// rebirths that arose from the same local variable number but a different
		// VariableAccessData. We do that pruning here.
		//
		// Here's an example of a rebirth that this would catch:
		//
		//     var x;
		//     if (foo) {
		//         if (bar) {
		//             x = 42;
		//         } else {
		//             x = 43;
		//         }
		//         print(x);
		//         x = 44;
		//     } else {
		//         x = 45;
		//     }
		//     print(x); // Without this check, we'd have a Phi for x = 42|43 here.
		//
		// FIXME: Consider feeding local variable numbers, not VariableAccessData*'s, as
		// the "variables" for SSACalculator. That would allow us to eliminate this
		// special case.
		// https://bugs.webkit.org/show_bug.cgi?id=136641
		if (headNode->variableAccessData() != variable)
			return nullptr;
		
		Node* phiNode = m_graph.addNode(
			variable->prediction(), Phi, block->at(0)->origin.withInvalidExit());
		FlushFormat format = variable->flushFormat();
		NodeFlags result = resultFor(format);
		phiNode->mergeFlags(result);
		return phiNode;
	});
```

Let's take this example:

```
Block 0:   ...                             defs: loc1 = D@3, loc2 = D@3
           Branch(c)                       → block 1 or block 2

Block 1:   D@7: ArithMul(b, 2)             defs: loc1 = D@7
           Jump                            → block 2

Block 2:   GetLocal(loc1)                  defs: none
           GetLocal(loc2)
           ...
```

Here, `loc1` needs a `Phi`. `loc2` does not, because it has only one definition and that definition dominates block 2.

Following the previous steps for `loc1`: blocks 0 and 1 both define it, and block 2 is a successor of both. `loc1` is live in block 2 because of `GetLocal(loc1)`. Its value can come from two different blocks, so it needs a `Phi`.

#### Step 3: Rewrite each block

Now the compiler needs to go through each block and substitute each `GetLocal` with its value. To do that, it has to answer the question: "What value does this variable hold at this exact moment?" It keeps the answers in a small table called `valueForOperand` (`DFGSSAConversionPhase.cpp`), for example `loc1 → D@3`. Take this program:

```js
let x = a + 1;              // x is loc1
let y;                      // y is loc2
if (c) y = 10; else y = 20;
print(y);
return x + y;
```

The input before SSA is:

```
Block 0:   D@1:  ArithAdd(a, 1)
           D@2:  SetLocal(D@1, loc1)
           D@3:  Branch(c)                 → block 1 or block 2

Block 1:   D@4:  JSConstant(10)
           D@5:  SetLocal(D@4, loc2)       → block 3

Block 2:   D@6:  JSConstant(20)
           D@7:  SetLocal(D@6, loc2)       → block 3

Block 3:   D@8:  GetLocal(loc2)
           D@9:  Print(D@8)                → block 4

Block 4:   D@10: GetLocal(loc1)
           D@11: GetLocal(loc2)
           D@12: ArithAdd(D@10, D@11)
           D@13: Return(D@12)
```

This is the table of defs that we get from steps 1 and 2:

| Block | Defs                                 |
| ----- | ------------------------------------ |
| 0     | `loc1 = D@1`                         |
| 1     | `loc2 = D@4`                         |
| 2     | `loc2 = D@6`                         |
| 3     | `loc2 = P` (the Phi counts as a def) |
| 4     | none                                 |

Block 4 has no `Phi` for either `loc1` or `loc2`, which means we need to look at the blocks that certainly run before it, blocks 3 and 0:

| Variable | Block 3 has a def? | Block 0 has a def? | Table        |
| -------- | ------------------ | ------------------ | ------------ |
| `loc1`   | no, keep climbing  | **yes: `D@1`**     | `loc1 → D@1` |
| `loc2`   | **yes: `P`**, stop |                    | `loc2 → P`   |

So the final output is:

```
Block 0:   D@1:  ArithAdd(a, 1)
	   D@3:  Branch(c)                 → block 1 or block 2

Block 1:   D@4:  JSConstant(10)
	   Upsilon(D@4, ^P)                → block 3

Block 2:   D@6:  JSConstant(20)
	   Upsilon(D@6, ^P)                → block 3

Block 3:   P:    Phi()
	   D@9:  Print(P)                  → block 4

Block 4:   D@12: ArithAdd(D@1, P)
	   D@13: Return(D@12)
```

We only check the dominating blocks because we need blocks that have certainly been executed before. Checking blocks 1 and 2 would not be safe, since we can't be sure which one ran. And since we are in ThreadedCPS, their values have already met in `P` in block 3.

The last part is the rewriting itself, for which we will look at a different example. The table in this case is `loc1 → D@20`, `loc2 → D@3`.

```
Block 2:   D@20: Phi()
           D@10: GetLocal(loc1)
           D@11: GetLocal(loc2)
           D@12: ArithAdd(D@10, D@11)
           D@13: Return(D@12)
```

This becomes:

```
Block 2:   D@20: Phi()
           D@12: ArithAdd(D@20, D@3)
           D@13: Return(D@12)
```

#### Step 4: Add Upsilons

The final step is the easiest one:

```
for each block S that we can jump to:
	for each Phi in S:
		look up the Phi's variable in the table
		insert Upsilon(that value, ^Phi), just before the Jump or Branch
```

For example:

```
Block 5:   D@50: ArithAdd(a, 4)
           D@51: SetLocal(D@50, loc3)      table: loc3 → D@50
           D@52: Jump                      → block 6

Block 6:   Q: Phi()                        // for loc3
```

1. Where can block 5 jump? To block 6.
2. Which `Phi`s are there? `Q`, for `loc3`.
3. What does the table say for `loc3`? `D@50`.

So the end of block 5 becomes:

```
Block 5:   D@50: ArithAdd(a, 4)
           Upsilon(D@50, ^Q)
           D@52: Jump                      → block 6
```

#### Full worked example

The input, with the defs recorded for each block:

```
def: loc1 = D@1, loc2 = D@3
Block 0:   D@1:  ArithMul(a, 3)
           D@2:  SetLocal(D@1, loc1)
           D@3:  JSConstant(1)
           D@4:  SetLocal(D@3, loc2)
           D@5:  Branch(c)                 → block 1 or block 2

def: loc2 = D@7
Block 1:   D@6:  GetLocal(loc1)
           D@7:  ArithAdd(D@6, 5)
           D@8:  SetLocal(D@7, loc2)
           D@9:  Jump                      → block 2

Block 2:   D@10: GetLocal(loc1)
           D@11: GetLocal(loc2)
           D@12: ArithAdd(D@10, D@11)
           D@13: Return(D@12)
```

Place the `Phi`. `loc2` has two defs that meet in block 2, so `P` becomes its def there:

```
def: loc1 = D@1, loc2 = D@3
Block 0:   D@1:  ArithMul(a, 3)
           D@2:  SetLocal(D@1, loc1)
           D@3:  JSConstant(1)
           D@4:  SetLocal(D@3, loc2)
           D@5:  Branch(c)                 → block 1 or block 2

def: loc2 = D@7
Block 1:   D@6:  GetLocal(loc1)
           D@7:  ArithAdd(D@6, 5)
           D@8:  SetLocal(D@7, loc2)
           D@9:  Jump                      → block 2

def: loc2 = P
Block 2:   P:    Phi()
           D@10: GetLocal(loc1)
           D@11: GetLocal(loc2)
           D@12: ArithAdd(D@10, D@11)
           D@13: Return(D@12)
```

Add the first `Upsilon` in block 0, replacing the `SetLocal` of `loc2`:

```
def: loc1 = D@1, loc2 = D@3
Block 0:   D@1:  ArithMul(a, 3)
           D@2:  SetLocal(D@1, loc1)
           D@3:  JSConstant(1)
		   Upsilon(D@3, ^P)
           D@5:  Branch(c)                 → block 1 or block 2

def: loc2 = D@7
Block 1:   D@6:  GetLocal(loc1)
           D@7:  ArithAdd(D@6, 5)
           D@8:  SetLocal(D@7, loc2)
           D@9:  Jump                      → block 2

def: loc2 = P
Block 2:   P:    Phi()
           D@10: GetLocal(loc1)
           D@11: GetLocal(loc2)
           D@12: ArithAdd(D@10, D@11)
           D@13: Return(D@12)
```

Finally, add the `Upsilon` in block 1, substitute each `GetLocal` using the table, and remove the remaining `SetLocal`s:

```
def: loc1 = D@1, loc2 = D@3
Block 0:   D@1:  ArithMul(a, 3)
           D@3:  JSConstant(1)
		   Upsilon(D@3, ^P)
           D@5:  Branch(c)                 → block 1 or block 2

table: loc1: D@1
def: loc2 = D@7
Block 1:   D@7:  ArithAdd(D@1, 5)
		   Upsilon(D@7, ^P)
           D@9:  Jump                      → block 2

table: loc1: D@1, loc2: P
def: loc2 = P
Block 2:   P:    Phi()
           D@12: ArithAdd(D@1, P)
           D@13: Return(D@12)
```

## 5. SSA

> A program is in SSA form if each variable is the target of exactly one assignment.

### 5.1 Straight-line reassignment

```text
x = 1
y = x + 1
x = 2
z = x + 1
```

becomes:

```text
x1 = 1
y  = x1 + 1
x2 = 2
z  = x2 + 1
```

### 5.2 Loop

```js
x = 0
y = 0
while (x < 10) {
  y = y + x
  x = x + 1
}
print(y)
```

SSA:

```text
Block #0:
  @x0 = 0
  @y0 = 0
  Jump -> #1

Block #1:
  @x  = Phi(@x0, @x1)
  @y  = Phi(@y0, @y1)
  @c  = CompareLess(@x, 10, Int32)
  Branch(@c) -> #2, #3

Block #2:
  @y1 = ArithAdd(@y, @x)
  @x1 = ArithAdd(@x, 1)
  Jump -> #1

Block #3:
  print(@y)
```

Each merge uses a `Phi`; each incoming edge supplies its value via `Upsilon(value, phi)` in the predecessor block. (`Upsilon`'s `child1` is the value and its `OpInfo` points at the target `Phi`.)

### 5.3 Branch join

```js
function f(c, a, b) {
  let x;
  if (c)
    x = a + 1;
  else
    x = b + 1;
  return x * 2;
}
```

SSA (DFG-style, checks abbreviated):

```text
Block #0:
  @cond = GetLocal(Local c)
  Branch(@cond) -> #1, #2

Block #1:
  @a1 = ArithAdd(@a, @one)
  Upsilon(@a1, @x)          // write into @x in #3
  Jump -> #3

Block #2:
  @b1 = ArithAdd(@b, @one)
  Upsilon(@b1, @x)
  Jump -> #3

Block #3:
  @x = Phi()                // no children; incoming values are the Upsilons
  @r = ArithMul(@x, @two)
  Return(@r)
```

In SSA form `Phi` produces a value, so `Return(@x)` would also be valid. In `ThreadedCPS` it is not — see §4.3 above.

### 5.4 Sum loop

```js
function sumTo(n) {
  let s = 0;
  for (let i = 0; i < n; ++i)
    s += i;
  return s;
}
```

```text
Block #0:
  @zero = JSConstant(Int32:0)
  Upsilon(@zero, @phiS)
  Upsilon(@zero, @phiI)
  Jump -> #1

Block #1:
  @phiS = Phi()
  @phiI = Phi()
  @cmp = CompareLess(@phiI, @n, Int32)
  Branch(@cmp) -> #2, #3

Block #2:
  @s1 = ArithAdd(@phiS, @phiI)
  @i1 = ArithAdd(@phiI, @one)
  Upsilon(@s1, @phiS)
  Upsilon(@i1, @phiI)
  Jump -> #1

Block #3:
  Return(@phiS)
```

### 5.5 OSR exit reconstruction

OSR exit = bailout from optimized code back to baseline/interpreter at a bytecode point (e.g., failed `CheckStructure` or numeric speculation).

The exit must rebuild the interpreter frame: arguments, locals, operand stack, and bytecode index.

Example:

```js
function f(o, x) {
  return g(o.a + x, 2);
}
```

```text
get o; get a
get x
add            // numeric speculation fails if x is a string
get 2
call g(2 args)
```

If `add` fails and exits at the `add` bytecode, the interpreter expects the operand stack to contain `[o.a, x]`. The JIT kept those in registers/optimized slots, not in interpreter stack slots, so the exit restores them via recovery info (`ValueRecovery`), then resumes at the bytecode index.

### 5.6 OSR exit in SSA

**What it's about.** To keep things simple, I left the **MovHints** out of the last programs (see the full worked example in §4.8). They come back now, because SSA creates a new problem for them.

**A quick reminder.** When a check fails, we exit to the slow version, which keeps every variable in a slot. A MovHint generates no machine code. It's a note: "if we exit after this point, put this node's value in this slot". The last note for a slot is the one that counts.

SetLocals disappear in SSA, but **MovHints stay**, because exits still need them. Here's the program from §4.8 again, with its MovHints. I've added `+ d` at the end, whose check may fail:

```js
let x = a * 3;             // x is loc1
let y = 1;                 // y is loc2
if (c) y = x + 5;
return x + y + d;          // exits if d isn't an int
```

```
Block 0:   D@1:  ArithMul(a, 3)
           MovHint(D@1, loc1)
           D@3:  JSConstant(1)
           MovHint(D@3, loc2)              ← note: loc2 is D@3
           Upsilon(D@3, ^P)
           D@5:  Branch(c)                 → block 1 or block 2

Block 1:   D@7:  ArithAdd(D@1, 5)
           MovHint(D@7, loc2)              ← note: loc2 is D@7
           Upsilon(D@7, ^P)
           D@9:  Jump                      → block 2

Block 2:   P:    Phi()
           D@12: ArithAdd(D@1, P)
           D@14: ArithAdd(D@12, d)         ← may EXIT here
           D@15: Return(D@14)
```

**The problem.** Imagine that the compiler is preparing the exit for `D@14`. It asks: "what goes in the slow version's `loc2`?" It looks for the last note, and finds two different ones, depending on how we arrived:

- directly from block 0: `loc2` is `D@3`
- through block 1: `loc2` is `D@7`

But there's only one exit at `D@14`, and it needs **one** answer that's right in both cases.

**Question:** which node always holds the right value of `loc2` in block 2? So which MovHint should the conversion add there, and where in the block would you put it?

**Answer:** `P`, so `MovHint(P, loc2)`

### 5.7 Flush and removing SetLocals

SSA is the global phase mode, where nodes can be optimized across blocks. But even before SSA, CPS lets you remove some operations as an optimization. For example, which `SetLocal` can you remove here?

```
Block 1:   D@1: ArithAdd(a, 1)
           D@2: SetLocal(D@1, loc1)
           D@3: ArithMul(b, 2)
           D@4: SetLocal(D@3, loc2)
           D@5: ArithAdd(D@3, 9)
           D@6: SetLocal(D@5, loc3)
           D@7: Jump(block 2)

Block 2:   D@8:  GetLocal(loc1)
           D@9:  GetLocal(loc3)
           D@10: ArithAdd(D@8, D@9)
           D@11: Return(D@10)
```

You can remove `D@4`: its value is never used through the local, because nobody reads `loc2`. So even though this is CPS, cross-block optimization takes care of that.

`Flush` changes this a bit, because a `SetLocal` cannot be removed when a later `GetLocal` or a `Flush` references it.

Take this program:

```
Block 1:   D@1: ArithAdd(a, 1)
           D@2: SetLocal(D@1, loc1)
           D@3: ArithMul(b, 2)
           D@4: SetLocal(D@3, loc2)
           D@5: ArithAdd(b, 9)
           D@6: SetLocal(D@5, loc3)
           D@7: Flush(loc2)
           D@8: Jump(block 2)

Block 2:   D@9:  GetLocal(loc3)
           D@10: Return(D@9)
```

It is transformed into:

```
Block 1:   D@1: ArithAdd(a, 1)
           D@3: ArithMul(b, 2)
           D@4: PutStack(D@3, loc2)
           D@5: ArithAdd(b, 9)
           D@8: Jump(block 2)

Block 2:    D@10: Return(D@5)
```

After optimization:

```
Block 1:   D@3: ArithMul(b, 2)
           D@4: PutStack(D@3, loc2)
           D@5: ArithAdd(b, 9)
           D@10: Return(D@5)
```

As you can guess, `D@2` is useless.

The program would also be transformed into this, where the check is kept:

```
Block 1:   D@1: Check(Int32:a) // check still needs to execute to make sure in slow version we behave correctly.
           D@3: ArithMul(b, 2)
           D@4: PutStack(D@3, loc2)
           D@5: ArithAdd(b, 9)
           D@10: Return(D@5)
```

Let's do another exercise:

```
Block 1:   D@1: ArithMul(Check:Int32:a, 3)
           D@2: SetLocal(D@1, loc1)
           D@3: ArithAdd(Int32:a, 4)
           D@4: SetLocal(D@3, loc2)
           D@5: Flush(loc1)
           D@6: Jump(block 2)

Block 2:   D@7:  GetLocal(loc1)
           D@8:  GetLocal(loc2)
           D@9:  ArithAdd(D@7, D@8)
           D@10: Return(D@9)
```

After SSA:

```
Block 1:   D@1: ArithMul(Check:Int32:a, 3)
           D@2: PutStack(D@1, loc1)
           D@3: ArithAdd(Int32:a, 4)
           D@6: Jump(block 2)

Block 2:   D@9:  ArithAdd(D@1, D@3)
           D@10: Return(D@9)
```

After SSA optimization:

```
Block 1:   D@1: ArithMul(Check:Int32:a, 3)
           D@2: PutStack(D@1, loc1)
           D@3: ArithAdd(Int32:a, 4)
           D@9:  ArithAdd(D@1, D@3)
           D@10: Return(D@9)
```
