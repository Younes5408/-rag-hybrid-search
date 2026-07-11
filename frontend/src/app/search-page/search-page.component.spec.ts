import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { SearchPageComponent } from './search-page.component';
import { HistoryService } from '../history.service';

describe('SearchPageComponent', () => {
  let history: HistoryService;

  beforeEach(async () => {
    localStorage.removeItem('rag-history');
    await TestBed.configureTestingModule({
      imports: [SearchPageComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();
    history = TestBed.inject(HistoryService);
  });

  it('does not query when the question is blank', () => {
    const fixture = TestBed.createComponent(SearchPageComponent);
    const cmp = fixture.componentInstance;
    cmp.question = '   ';
    cmp.ask();
    expect(cmp.loading).toBe(false);
    expect(cmp.result).toBeUndefined();
  });

  it('shows a skeleton while loading', () => {
    const fixture = TestBed.createComponent(SearchPageComponent);
    const cmp = fixture.componentInstance;
    cmp.question = 'How many PTO days?';
    cmp.ask();
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('.skeleton')).toBeTruthy();
  });

  it('renders the answer and records it in history', () => {
    const fixture = TestBed.createComponent(SearchPageComponent);
    const httpMock = TestBed.inject(HttpTestingController);
    const cmp = fixture.componentInstance;
    cmp.question = 'How many PTO days?';
    cmp.ask();
    httpMock.expectOne('/api/query').flush({
      answer: '20 days [1].', sources: ['hr_pto_policy.md'],
      retrieval_ms: 87, generation_ms: 355,
    });
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelector('.answer')?.textContent).toContain('20 days');
    expect(el.querySelector('.chip')?.textContent).toContain('hr_pto_policy.md');
    expect(history.list().length).toBe(1);
    expect(history.list()[0].question).toBe('How many PTO days?');
  });

  it('shows an error card on HTTP failure and records nothing', () => {
    const fixture = TestBed.createComponent(SearchPageComponent);
    const httpMock = TestBed.inject(HttpTestingController);
    const cmp = fixture.componentInstance;
    cmp.question = 'anything';
    cmp.ask();
    httpMock.expectOne('/api/query').flush('boom', { status: 500, statusText: 'Server Error' });
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('.error-card')).toBeTruthy();
    expect(history.list().length).toBe(0);
  });

  it('displays a pre-selected history entry without querying', () => {
    history.selected = {
      question: 'old q', answer: 'old a', sources: ['doc.md'],
      retrieval_ms: 10, generation_ms: 20, timestamp: Date.now(),
    };
    const fixture = TestBed.createComponent(SearchPageComponent);
    fixture.detectChanges();
    const cmp = fixture.componentInstance;
    expect(cmp.result?.answer).toBe('old a');
    expect(cmp.fromHistory).toBeTrue();
    expect(history.selected).toBeUndefined(); // consumed
  });
});
