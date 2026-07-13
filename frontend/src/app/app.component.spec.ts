import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { AppComponent } from './app.component';
import { routes } from './app.routes';

// header.payload.signature with a far-future exp
function tokenWithExp(expSeconds: number): string {
  const payload = btoa(JSON.stringify({ sub: 'alice', exp: expSeconds }));
  return `h.${payload}.s`;
}

describe('AppComponent (shell)', () => {
  beforeEach(async () => {
    localStorage.setItem('rag-token', tokenWithExp(9999999999));
    await TestBed.configureTestingModule({
      imports: [AppComponent],
      providers: [provideRouter(routes), provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();
  });

  afterEach(() => localStorage.clear());

  it('should create the app', () => {
    const fixture = TestBed.createComponent(AppComponent);
    expect(fixture.componentInstance).toBeTruthy();
  });

  it('renders the brand and the three tabs', () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelector('.brand')?.textContent).toContain('Internal Docs Search');
    const tabs = Array.from(el.querySelectorAll('.tabs a')).map((a) => a.textContent?.trim());
    expect(tabs).toEqual(['Search', 'History', 'Stats']);
  });
});
