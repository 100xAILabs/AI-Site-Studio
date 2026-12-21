import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Loader2, ShieldAlert } from "lucide-react";
import Navbar from "@/components/layout/Navbar";
import SystemLogsPanel from "@/components/admin/SystemLogsPanel";
import { useAppAuth } from "@/lib/auth";
import "./Page.css";

export default function AdminLogsPage() {
  const { getToken } = useAppAuth();
  const [authToken, setAuthToken] = useState(null);

  useEffect(() => {
    getToken().then(setAuthToken);
  }, [getToken]);

  return (
    <>
      <Navbar />
      <div className="admin-logs-page">
        <div className="container-xl py-8">
          <div className="admin-logs-header">
            <div>
              <div className="flex items-center gap-2 text-primary font-semibold text-xs mb-1">
                <ShieldAlert className="w-4 h-4" /> System Diagnostics
              </div>
              <h1 className="text-2xl font-bold">System Logs</h1>
            </div>
            <Link to="/admin" className="admin-logs-back">
              <ArrowLeft className="w-4 h-4" /> Back to Admin Console
            </Link>
          </div>

          {!authToken ? (
            <div className="flex items-center justify-center py-20">
              <Loader2 className="w-7 h-7 animate-spin text-primary" />
            </div>
          ) : (
            <SystemLogsPanel authToken={authToken} standalone={true} />
          )}
        </div>
      </div>
    </>
  );
}
