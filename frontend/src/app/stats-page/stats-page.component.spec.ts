import { TestBed } from '@angular/core/testing';
import { StatsPageComponent } from './stats-page.component';
import { HistoryService } from '../history.service';

describe('StatsPageComponent', () => {
  beforeEach(async () => {
    localStorage.removeItem('rag-history');
    await TestBed.configureTestingModule({ imports: [StatsPageComponent] }).compileComponents();
  });

  it('renders four stat cards from the service', () => {
    TestBed.inject(HistoryService).add({
      question: 'q', answer: 'a', sources: [],
      retrieval_ms: 100, generation_ms: 200, timestamp: Date.now(),
    });
    const fixture = TestBed.createComponent(StatsPageComponent);
    fixture.detectChanges();
    const values = Array.from(fixture.nativeElement.querySelectorAll('.stat-value'))
      .map((n) => (n as HTMLElement).textContent?.trim());
    expect(values.length).toBe(4);
    expect(values[0]).toContain('1');     // total
    expect(values[3]).toContain('100');   // refusal rate % (single refused entry)
  });

  it('clear requires two clicks and then empties history', () => {
    const history = TestBed.inject(HistoryService);
    history.add({ question: 'q', answer: 'a', sources: ['s.md'], retrieval_ms: 1, generation_ms: 2, timestamp: Date.now() });
    const fixture = TestBed.createComponent(StatsPageComponent);
    fixture.detectChanges();
    const cmp = fixture.componentInstance;
    cmp.clear();                 // arms
    expect(history.list().length).toBe(1);
    cmp.clear();                 // confirms
    expect(history.list().length).toBe(0);
  });
});
