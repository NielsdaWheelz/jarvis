# exact offline reader selection on older docker engines

an indexed archive can supply several linux manifests. docker api 1.47 and earlier omits the selected manifest descriptor from container inspection. the recovery check proves that at least one reachable linux-configured manifest has its config and every layer in the archive. that candidate can belong to a different architecture. a warm daemon might run a cached native image whose bytes are missing from the archive. the successful live read then proves execution on that engine alone.

using the 1.44 api on docker desktop, a clean synthetic index with two arm64 descriptors restored successfully with either the first or the second manifest omitted. requiring all advertised siblings would reject those runnable archives. container inspection returned the root index id and no selected manifest descriptor on 1.44.

resolve by identifying the exact offline runnable member on the older engine and verifying its reachable archive bytes while preserving both sparse layouts, existing release images and the supplied reader image identity. exercise distinguishable same-platform contents with a warm cache and an independently cold load.
