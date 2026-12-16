export const date = (iso: string) =>
  new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
export const signals: Record<string, string> = {
  welcome: 'Welcome',
  verify: 'Email verification',
  signup: 'Registration',
  password: 'Password reset',
  order: 'Order receipt',
};
