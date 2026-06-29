/** Localized HTML5 constraint messages for password inputs. */
export function setPasswordInputValidity(event, t) {
  const input = event.target;
  if (input.validity.valueMissing) {
    input.setCustomValidity(t('auth.passwordRequired'));
  } else if (input.validity.tooShort) {
    input.setCustomValidity(t('auth.passwordTooShort'));
  } else {
    input.setCustomValidity('');
  }
}

export function clearInputValidity(event) {
  event.target.setCustomValidity('');
}
