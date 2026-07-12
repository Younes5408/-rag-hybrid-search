import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { of, throwError } from 'rxjs';
import { LoginPageComponent } from './login-page.component';
import { AuthService } from '../auth/auth.service';

describe('LoginPageComponent', () => {
  let auth: { login: jasmine.Spy };
  let router: { navigate: jasmine.Spy };

  beforeEach(() => {
    auth = { login: jasmine.createSpy('login') };
    router = { navigate: jasmine.createSpy('navigate') };
    TestBed.configureTestingModule({
      imports: [LoginPageComponent],
      providers: [
        { provide: AuthService, useValue: auth },
        { provide: Router, useValue: router },
      ],
    });
  });

  it('navigates to / on successful login', () => {
    auth.login.and.returnValue(of(void 0));
    const cmp = TestBed.createComponent(LoginPageComponent).componentInstance;
    cmp.username = 'alice';
    cmp.password = 'pw';
    cmp.submit();
    expect(auth.login).toHaveBeenCalledWith('alice', 'pw');
    expect(router.navigate).toHaveBeenCalledWith(['/']);
  });

  it('shows an error and stays on 401', () => {
    auth.login.and.returnValue(throwError(() => ({ status: 401 })));
    const cmp = TestBed.createComponent(LoginPageComponent).componentInstance;
    cmp.username = 'alice';
    cmp.password = 'bad';
    cmp.submit();
    expect(cmp.error).toBeTruthy();
    expect(router.navigate).not.toHaveBeenCalled();
  });
});
