"use client";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { tokens } from "@/lib/client";

// /admin: go to the console if signed in, otherwise to the organizer sign-in page.
export default function AdminHome() {
  const router = useRouter();
  useEffect(() => {
    router.replace(tokens.admin() ? "/admin/institutes" : "/admin/login");
  }, [router]);
  return null;
}
