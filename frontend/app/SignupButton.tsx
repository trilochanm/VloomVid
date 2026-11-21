"use client";

import { useAuthSession } from "./useAuthSession";

export default function SignupButton() {
  const { token, isValidated } = useAuthSession();

  function handleClick() {
    if (token && isValidated) {
      const el = document.getElementById("try-generator");
      if (el) {
        el.scrollIntoView({ behavior: "smooth" });
      } else {
        window.location.href = "/#try-generator";
      }
    } else {
      window.location.href = "/register";
    }
  }

  return (
    <button
      type="button"
      onClick={handleClick}
      className="mt-6 w-full rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 px-5 py-4 font-semibold text-white shadow-lg shadow-violet-200 transition hover:brightness-110"
    >
      {token && isValidated
        ? "Go to video generator →"
        : "Get started to generate a video →"}
    </button>
  );
}
