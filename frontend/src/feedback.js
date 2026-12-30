import { createContext, useContext } from "react";

export const FeedbackContext = createContext(null);

// run(action, { success, warning, done }): shows progress while `action` runs,
// then a message. If the server refuses a roster for breaking rules, the person
// sees the problems and can confirm, which calls action(true).
//
// confirm({ title, text, action, danger }): asks first; resolves to true or false.
export const useFeedback = () => useContext(FeedbackContext);
