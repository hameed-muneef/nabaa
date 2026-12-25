import { describe, expect, it } from 'vitest';
import {
  applyCorrections,
  countByAction,
  diffCorrections,
  latestByWell,
  loadDecisions,
  loadPendingSnapshot,
  loadReviewer,
  saveDecision,
  savePendingSnapshot,
  saveReviewer,
  type ReviewDecision,
  type ReviewStorage,
} from './review-store';

function memoryStorage(): ReviewStorage & { dump: () => Record<string, string> } {
  const map: Record<string, string> = {};
  return {
    getItem: (key) => map[key] ?? null,
    setItem: (key, value) => {
      map[key] = value;
    },
    dump: () => map,
  };
}

function decision(overrides: Partial<ReviewDecision> = {}): ReviewDecision {
  return {
    contributionId: 1,
    action: 'approved',
    reviewer: 'فاتح',
    decidedAt: '2026-12-25T09:00:00Z',
    verification: 'witnessed',
    corrections: [],
    note: null,
    synced: false,
    ...overrides,
  };
}

describe('قرارات المراجعة', () => {
  it('تبقى بعد إعادة القراءة من التخزين', () => {
    const storage = memoryStorage();
    saveDecision(decision(), storage);
    const loaded = loadDecisions(storage);
    expect(loaded).toHaveLength(1);
    expect(loaded[0]?.reviewer).toBe('فاتح');
    expect(loaded[0]?.decidedAt).toBe('2026-12-25T09:00:00Z');
  });

  it('لا يمحو القرار السابق: التاريخ كامل والأحدث يُقرأ', () => {
    const storage = memoryStorage();
    saveDecision(decision({ verification: 'claim' }), storage);
    saveDecision(decision({ verification: 'documented', decidedAt: '2026-12-26T09:00:00Z' }), storage);
    const loaded = loadDecisions(storage);
    expect(loaded).toHaveLength(2);
    const latest = latestByWell(loaded).get(1);
    expect(latest?.verification).toBe('documented');
  });

  it('يحفظ القيمة السابقة عند التصحيح', () => {
    const corrections = diffCorrections(
      { depth_m: 300, static_level_m: null },
      { depth_m: '320', static_level_m: '' },
      ['depth_m', 'static_level_m'],
    );
    expect(corrections).toEqual([{ field: 'depth_m', from: '300', to: '320' }]);
  });

  it('يطبّق التصحيح على العرض دون المساس بما لم يُعدّل', () => {
    const record = { id: 4, depth_m: 300, claimed_outcome: 'dry' };
    const corrected = applyCorrections(record, decision({ corrections: [{ field: 'depth_m', from: '300', to: '320' }] }));
    expect(corrected.depth_m).toBe('320');
    expect(corrected.claimed_outcome).toBe('dry');
  });

  it('الرفض ليس اعتمادًا في الأعداد', () => {
    const decisions = [
      decision({ contributionId: 1, action: 'approved' }),
      decision({ contributionId: 2, action: 'rejected' }),
    ];
    expect(countByAction(decisions)).toEqual({ approved: 1, rejected: 1 });
  });

  it('قرار لاحق يبدّل الحكم على السجل نفسه بلا تكرار في العدّ', () => {
    const decisions = [
      decision({ contributionId: 3, action: 'rejected' }),
      decision({ contributionId: 3, action: 'approved' }),
    ];
    expect(countByAction(decisions)).toEqual({ approved: 1, rejected: 0 });
  });

  it('لقطة القائمة تبقى للعمل بلا شبكة، واسم المشرف يبقى', () => {
    const storage = memoryStorage();
    savePendingSnapshot([{ id: 1 }, { id: 2 }], storage, '2026-12-25T08:00:00Z');
    const snapshot = loadPendingSnapshot(storage);
    expect(snapshot?.rows).toHaveLength(2);
    expect(snapshot?.at).toBe('2026-12-25T08:00:00Z');
    saveReviewer('فاتح', storage);
    expect(loadReviewer(storage)).toBe('فاتح');
  });

  it('تخزين تالف لا يكسر الشاشة', () => {
    const storage = memoryStorage();
    storage.setItem('nabaa.review.decisions.v1', '{ليس JSON');
    expect(loadDecisions(storage)).toEqual([]);
  });
});
