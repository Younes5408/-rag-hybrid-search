import { TestBed } from '@angular/core/testing';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideHttpClient } from '@angular/common/http';
import { AuthService } from './auth.service';

// header.payload.signature with a far-future exp
function tokenWithExp(expSeconds: number): string {
  const payload = btoa(JSON.stringify({ sub: 'alice', exp: expSeconds }));
  return `h.${payload}.s`;
}

describe('AuthService', () => {
  let svc: AuthService;
  let http: HttpTestingController;

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [AuthService, provideHttpClient(), provideHttpClientTesting()],
    });
    svc = TestBed.inject(AuthService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('login stores the token', () => {
    svc.login('alice', 'pw').subscribe();
    const req = http.expectOne('/api/auth/login');
    expect(req.request.body).toEqual({ username: 'alice', password: 'pw' });
    req.flush({ access_token: tokenWithExp(9999999999), token_type: 'bearer', expires_in: 3600 });
    expect(svc.token()).toContain('h.');
    expect(svc.isLoggedIn()).toBeTrue();
  });

  it('logout clears the token', () => {
    localStorage.setItem('rag-token', tokenWithExp(9999999999));
    svc.logout();
    expect(svc.token()).toBeNull();
    expect(svc.isLoggedIn()).toBeFalse();
  });

  it('isLoggedIn is false for an expired token', () => {
    localStorage.setItem('rag-token', tokenWithExp(1));
    expect(svc.isLoggedIn()).toBeFalse();
  });

  it('isLoggedIn handles base64url + UTF-8 payloads', () => {
    // {"sub":"josé???>>>","exp":9999999999} — base64url-encoded (contains "-"
    // and "_", no padding); plain atob() throws on it
    const payload = 'eyJzdWIiOiJqb3PDqT8_Pz4-PiIsImV4cCI6OTk5OTk5OTk5OX0';
    localStorage.setItem('rag-token', `h.${payload}.s`);
    expect(svc.isLoggedIn()).toBeTrue();
  });
});
