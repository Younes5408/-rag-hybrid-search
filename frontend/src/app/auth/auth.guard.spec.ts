import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { authGuard } from './auth.guard';
import { AuthService } from './auth.service';

describe('authGuard', () => {
  let loggedIn: boolean;
  let router: { createUrlTree: jasmine.Spy };

  beforeEach(() => {
    loggedIn = false;
    router = { createUrlTree: jasmine.createSpy('createUrlTree').and.returnValue('URLTREE') };
    TestBed.configureTestingModule({
      providers: [
        { provide: AuthService, useValue: { isLoggedIn: () => loggedIn } },
        { provide: Router, useValue: router },
      ],
    });
  });

  it('allows navigation when logged in', () => {
    loggedIn = true;
    const result = TestBed.runInInjectionContext(() => authGuard({} as any, {} as any));
    expect(result).toBeTrue();
  });

  it('redirects to /login when not logged in', () => {
    const result = TestBed.runInInjectionContext(() => authGuard({} as any, {} as any));
    expect(router.createUrlTree).toHaveBeenCalledWith(['/login']);
    expect(result).toBe('URLTREE' as any);
  });
});
