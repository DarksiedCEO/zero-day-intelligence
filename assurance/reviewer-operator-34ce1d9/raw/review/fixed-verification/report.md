# Closure of the late inner receipt discrepancy

The original fault hook now results in CLI exit 1, an owned failure record at transport_final_readback and no operator.json. The previously observed 208-byte receipt was again truncated to one byte during postflight. The healthy control still returned 0 and published the correct inner digest. An unrelated source identity disagreement still returned 1 at postflight. The relocated check.py differs from the original detector only in its parent index for locating the checkout.

Two additional local storage controls returned 1 at the final inner read. One atomically rewrote the owned synthetic receipt with its exact 208 original bytes but a different observed inode. The other raised an ordinary I/O error at the second inner read while leaving the bytes unchanged. Both withheld operator.json. The failure rows include the originating attempt ID, fixture ID, qualification HELD, reviewer activation UNVERIFIED and zero model invocations.

The original false-success records and inventory remain in the parent directory. The original implementation retained under original-hash-matched was reconstructed from the later source and compared byte-for-byte by SHA-256 to its contemporaneous digest. Reviewed-source files are actual corrected working-tree copies. The first probe wrapper returned 0, chunk 0ab830, and the additional probe wrapper returned 0, chunk 185695. The nested CLI return codes are saved in their per-case JSON.

These checks used public synthetic data, a fixed mock transport and source-check state with real operator records, readback, rename and CLI handling. No additional material lifecycle defect was observed in this bounded closure review.
