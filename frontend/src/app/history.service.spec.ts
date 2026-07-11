import { HistoryService, HistoryEntry } from './history.service';

function entry(over: Partial<HistoryEntry> = {}): HistoryEntry {
  return {
    question: 'How many PTO days?',
    answer: '20 days [1].',
    sources: ['hr_pto_policy.md'],
    retrieval_ms: 100,
    generation_ms: 300,
    timestamp: Date.now(),
    ...over,
  };
}

describe('HistoryService', () => {
  let service: HistoryService;

  beforeEach(() => {
    localStorage.removeItem('rag-history');
    service = new HistoryService();
  });

  it('starts empty', () => {
    expect(service.list()).toEqual([]);
  });

  it('adds entries newest-first', () => {
    service.add(entry({ question: 'first' }));
    service.add(entry({ question: 'second' }));
    expect(service.list()[0].question).toBe('second');
    expect(service.list().length).toBe(2);
  });

  it('persists to localStorage and reloads', () => {
    service.add(entry({ question: 'persisted' }));
    const fresh = new HistoryService();
    expect(fresh.list()[0].question).toBe('persisted');
  });

  it('caps history at 50 entries', () => {
    for (let i = 0; i < 55; i++) service.add(entry({ question: `q${i}` }));
    expect(service.list().length).toBe(50);
    expect(service.list()[0].question).toBe('q54'); // newest kept
  });

  it('detects refusals by empty sources', () => {
    expect(service.isRefusal(entry({ sources: [] }))).toBeTrue();
    expect(service.isRefusal(entry())).toBeFalse();
  });

  it('computes stats (rounded, refusalRate as percent)', () => {
    service.add(entry({ retrieval_ms: 100, generation_ms: 300 }));
    service.add(entry({ retrieval_ms: 200, generation_ms: 500, sources: [] }));
    const s = service.stats();
    expect(s.total).toBe(2);
    expect(s.avgRetrievalMs).toBe(150);
    expect(s.avgGenerationMs).toBe(400);
    expect(s.refusalRate).toBe(50);
  });

  it('stats on empty history are all zero', () => {
    expect(service.stats()).toEqual({ total: 0, avgRetrievalMs: 0, avgGenerationMs: 0, refusalRate: 0 });
  });

  it('clear() empties list and storage', () => {
    service.add(entry());
    service.clear();
    expect(service.list()).toEqual([]);
    expect(new HistoryService().list()).toEqual([]);
  });
});
