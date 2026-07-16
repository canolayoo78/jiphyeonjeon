/*
 * Decompiled with CFR 0.152.
 */
package com.ssafy.api.service;

import com.ssafy.api.request.ConferenceCreatePostReq;
import com.ssafy.api.response.ConferenceRes;
import com.ssafy.db.entity.User;
import java.util.List;

public interface ConferenceService {
    public List<ConferenceRes> getConferenceList(String var1, String var2);

    public ConferenceRes getConferenceDetail(Long var1);

    public ConferenceRes createConference(ConferenceCreatePostReq var1, User var2);

    public boolean joinConference(Long var1, User var2);

    public boolean leaveConference(Long var1, User var2);

    public boolean endConference(Long var1, User var2);
}

