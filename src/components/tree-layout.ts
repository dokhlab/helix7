/**
 * Layout of the classification tree with collapsible branches.
 *
 * The full hierarchy (class → ligand type → family → receptor) is fixed;
 * what is drawn is a pruned copy in which every collapsed node has lost its
 * children and carries the number of receptors folded into it.
 */
import { cluster, hierarchy, type HierarchyNode, type HierarchyPointNode } from "d3";
import type { TreeNode } from "@/lib/types";

export interface Datum extends TreeNode {
  children?: Datum[];
  /** Set on a collapsed branch: receptors hidden beneath it. */
  collapsedCount?: number;
}
export type Node = HierarchyPointNode<Datum>;

const byName = (a: HierarchyNode<Datum>, b: HierarchyNode<Datum>) => (a.data.name > b.data.name ? 1 : -1);

/** The whole tree, never pruned: search vocabulary, ancestors and receptor counts come from here. */
export function fullHierarchy(tree: TreeNode): HierarchyNode<Datum> {
  return hierarchy<Datum>(tree as Datum).count().sort(byName);
}

function prune(node: Datum, collapsed: Set<string>, counts: Map<string, number>): Datum {
  if (!node.children?.length) return node;
  if (collapsed.has(node.slug)) return { ...node, children: undefined, collapsedCount: counts.get(node.slug) ?? 0 };
  return { ...node, children: node.children.map((c) => prune(c, collapsed, counts)) };
}

/**
 * Radial positions (x = angle, y = radius) of the tree with `collapsed`
 * branches folded. Receptors sit on the rim; every branch node sits on the
 * ring of its level, whether open or folded, so folding a branch never moves
 * it to another level.
 */
export function layoutTree(
  tree: TreeNode,
  collapsed: Set<string>,
  counts: Map<string, number>,
  rim: number,
  levelRadius: (depth: number) => number,
): Node {
  const root = hierarchy<Datum>(prune(tree as Datum, collapsed, counts)).sort(byName);
  // A folded branch is one tip standing for many receptors: give it room, or
  // several folded neighbours (and their counts) land on top of each other.
  const pad = root.leaves().length / 40;
  const room = (n: HierarchyNode<Datum>) => (n.data.collapsedCount != null ? pad : 0);
  const laid = cluster<Datum>()
    .size([2 * Math.PI, rim])
    .separation((a, b) => (a.parent === b.parent ? 1 : 2) + room(a) + room(b))(root);
  laid.each((n) => {
    n.y = n.children || n.data.collapsedCount != null ? levelRadius(n.depth) : rim;
  });
  return laid;
}

export const LEVEL_NAME = ["GPCRome", "Class", "Ligand type", "Family"] as const;
