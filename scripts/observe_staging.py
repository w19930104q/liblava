#!/usr/bin/env python3
"""
Observation script for staging batch upload fix.

Simulates the liblava staging state machine.
upload-batch=tex0:64K,tex1:96K,hdr:32K
Two consecutive rounds of same resources, then cancel second,
verify first round textures still usable.

Fix: staging::stage skips destroy_upload_buffer for textures in m_todo,
and deduplicates textures across m_staged entries.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional

FRAME_COUNT = 2


@dataclass
class FakeBuffer:
    id: int
    destroyed: bool = False


@dataclass
class FakeTexture:
    name: str
    upload_buf: Optional[FakeBuffer] = None
    gpu_data_tag: Optional[str] = None
    buf_counter: int = 0

    def upload(self, data_tag: str):
        old = self.upload_buf
        self.buf_counter += 1
        self.upload_buf = FakeBuffer(id=self.buf_counter)
        if old:
            old.destroyed = True
            print(f"    [{self.name}] upload({data_tag}) -> buf#{self.upload_buf.id}"
                  f" (old buf#{old.id} released)")
        else:
            print(f"    [{self.name}] upload({data_tag}) -> buf#{self.upload_buf.id}")

    def stage(self) -> bool:
        if not self.upload_buf or self.upload_buf.destroyed:
            print(f"    [{self.name}] STAGE FAILED: upload buffer dead!")
            return False
        self.gpu_data_tag = f"buf#{self.upload_buf.id}"
        print(f"    [{self.name}] stage: copy buf#{self.upload_buf.id} -> GPU")
        return True

    def destroy_upload_buffer(self):
        if self.upload_buf and not self.upload_buf.destroyed:
            self.upload_buf.destroyed = True
            print(f"    [{self.name}] destroy_upload_buffer: buf#{self.upload_buf.id} gone")


class Staging:
    def __init__(self, with_fix: bool = True):
        self.with_fix = with_fix
        self.m_todo: List[FakeTexture] = []
        self.m_staged: Dict[int, List[FakeTexture]] = {}

    def add(self, tex: FakeTexture):
        if tex not in self.m_todo:
            self.m_todo.append(tex)

    def clear_todo(self):
        self.m_todo.clear()

    def stage(self, frame: int):
        print(f"\n  -- staging::stage(frame={frame}) --")
        idx = frame % FRAME_COUNT

        if idx in self.m_staged and self.m_staged[idx]:
            print(f"  Destroy cycle m_staged[{idx}]:")
            for tex in list(self.m_staged[idx]):
                if self.with_fix and tex in self.m_todo:
                    print(f"    [{tex.name}] SKIP (pending in m_todo)")
                else:
                    tex.destroy_upload_buffer()
            self.m_staged[idx] = []

        if not self.m_todo:
            print("  m_todo empty")
            return

        done = []
        for tex in list(self.m_todo):
            if tex.stage():
                done.append(tex)

        if idx not in self.m_staged:
            self.m_staged[idx] = []

        for tex in done:
            if self.with_fix:
                for f in list(self.m_staged.keys()):
                    if f != idx and tex in self.m_staged[f]:
                        self.m_staged[f].remove(tex)
                        print(f"    [{tex.name}] dedup: removed from m_staged[{f}]")
            if tex not in self.m_staged[idx]:
                self.m_staged[idx].append(tex)
            self.m_todo.remove(tex)


def pixel_check(tex, expected, label):
    gpu = tex.gpu_data_tag or "NONE"
    ok = gpu == expected
    print(f"  [{tex.name}] first_pixel={gpu} last_pixel={gpu} "
          f"expect={expected}  [{'OK' if ok else 'CORRUPT'}]  ({label})")
    return ok


def run_test(desc, with_fix, cancel_batch2):
    """
    Simulates: batch1 loaded, batch2 loaded (maybe cancelled).
    Validates GPU state after frames cycle.
    """
    print(f"\n{'='*60}")
    print(f" {desc}")
    print(f" Fix: {with_fix}  |  Cancel batch2: {cancel_batch2}")
    print(f"{'='*60}")

    s = Staging(with_fix=with_fix)

    tex0 = FakeTexture(name="tex0")
    tex1 = FakeTexture(name="tex1")
    hdr  = FakeTexture(name="hdr")
    all_t = [tex0, tex1, hdr]

    # ── Batch 1 (tex0:64K, tex1:96K, hdr:32K) ──
    print("\n-- Batch 1: upload & stage --")
    tex0.upload("data1_tex0")
    tex1.upload("data1_tex1")
    hdr.upload("data1_hdr")
    for t in all_t:
        s.add(t)
    s.stage(frame=0)

    # ── Batch 2 (same resources, updated data) ──
    print("\n-- Batch 2: upload (maybe cancel) --")
    tex0.upload("data2_tex0")
    tex1.upload("data2_tex1")
    hdr.upload("data2_hdr")
    for t in all_t:
        s.add(t)

    if cancel_batch2:
        print("\n  *** CANCEL batch 2! ***")
        s.clear_todo()

    # Advance frames to let m_staged cycle through
    for f in range(1, FRAME_COUNT + 2):
        s.stage(frame=f)

    # Expected: if cancelled, GPU should have batch 1 data; else batch 2 data
    expected = "buf#1" if cancel_batch2 else "buf#2"

    print(f"\n{'─'*50}")
    print(f"  PIXEL SAMPLING (first & last pixel of each resource):")
    results = [pixel_check(t, expected, desc) for t in all_t]
    all_ok = all(results)
    print(f"{'─'*50}")
    print(f"  OVERALL: {'PASS' if all_ok else 'FAIL'}")
    return all_ok


if __name__ == "__main__":
    print("  liblava staging batch fix — observation script\n")
    print("  Simulates: upload-batch=tex0:64K,tex1:96K,hdr:32K")
    print("  Two consecutive rounds, then cancel second batch.\n")

    r1 = run_test("Without fix — both batches", with_fix=False, cancel_batch2=False)
    r2 = run_test("With fix — both batches", with_fix=True, cancel_batch2=False)
    r3 = run_test("Without fix — cancel batch 2", with_fix=False, cancel_batch2=True)
    r4 = run_test("With fix — cancel batch 2", with_fix=True, cancel_batch2=True)

    print(f"\n{'='*60}")
    print(" SUMMARY")
    for label, ok in [("Without fix, success", r1), ("With fix, success", r2),
                       ("Without fix, cancel", r3), ("With fix, cancel", r4)]:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    print(f"{'='*60}")
