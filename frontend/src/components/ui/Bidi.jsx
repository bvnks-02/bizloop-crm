// Direction isolation for values that must not be reordered by surrounding Arabic text (audit 2.2).
// Ltr: phone numbers, emails, IDs. UserText: names typed by people, whatever script they are in.
export const Ltr = ({ children }) => (children ? <bdi dir="ltr">{children}</bdi> : null);
export const UserText = ({ children }) => (children ? <bdi>{children}</bdi> : null);
