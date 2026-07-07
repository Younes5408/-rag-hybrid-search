import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { HistoryPageComponent } from './history-page.component';
import { HistoryService, HistoryEntry } from '../history.service';

const E: HistoryEntry = {
  question: 'How many PTO days?', answer: '20 [1].', sources: ['hr_pto_policy.md'],
  retrieval_ms: 87, generation_ms: 355, timestamp: Date.now() - 120_000,
};

describe('HistoryPageComponent', () => {
  beforeEach(async () => {
    localStorage.removeItem('rag-history');
    await TestBed.configureTestingModule({
      imports: [HistoryPageComponent],
      providers: [provideRouter([])],
    }).compileComponents();
  });

  it('shows an empty state when there is no history', () => {
    const fixture = TestBed.createComponent(HistoryPageComponent);
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('.empty')?.textContent).toContain('No questions yet');
  });

  it('lists entries with relative time', () => {
    TestBed.inject(HistoryService).add(E);
    const fixture = TestBed.createComponent(HistoryPageComponent);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelector('.entry .question')?.textContent).toContain('PTO days');
    expect(el.querySelector('.entry .meta')?.textContent).toContain('min ago');
  });

  it('open() stores the selection and navigates home', () => {
    const history = TestBed.inject(HistoryService);
    history.add(E);
    const router = TestBed.inject(Router);
    const nav = spyOn(router, 'navigateByUrl');
    const fixture = TestBed.createComponent(HistoryPageComponent);
    fixture.componentInstance.open(history.list()[0]);
    expect(history.selected?.question).toBe(E.question);
    expect(nav).toHaveBeenCalledWith('/');
  });
});
