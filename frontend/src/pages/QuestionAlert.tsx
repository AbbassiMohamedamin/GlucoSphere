import { Navigate, useNavigate } from "react-router-dom";

import { useMarkNotificationRead, useNextQuestions, useNotifications } from "@/api/hooks";
import { PageStyle } from "@/components/template/PageStyle";
import { QuestionAlertCss } from "@/template/css";
import { QuestionAlertView } from "@/template/QuestionAlert.view";

/** The "we have one new question for you" pop-up shown after sign-in. */
export default function QuestionAlert() {
  const navigate = useNavigate();
  const { data: next, isLoading } = useNextQuestions(1);
  const { data: notes } = useNotifications(true);
  const markRead = useMarkNotificationRead();

  const question = next?.questions[0];
  if (!isLoading && !question) return <Navigate to="/dashboard" replace />;

  const dismiss = () => {
    for (const note of notes ?? []) {
      if (note.kind === "new_question") markRead.mutate(note.id);
    }
  };

  const v = {
    question: question?.text ?? "Loading…",
    answerHref: "/profile-bot",
    later: () => {
      dismiss();
      navigate("/dashboard");
    },
  };

  return (
    <>
      <PageStyle css={QuestionAlertCss} />
      <div onClickCapture={(e) => (e.target as HTMLElement).closest("a[href='/profile-bot']") && dismiss()}>
        <QuestionAlertView v={v} />
      </div>
    </>
  );
}
