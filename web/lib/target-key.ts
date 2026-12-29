// The shape of a target key as the inventory and discovery pages accept it (review item 13: one definition). A key
// that does not match is refused before the API is called. The API checks the key itself.
export const TARGET_KEY_PATTERN = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
