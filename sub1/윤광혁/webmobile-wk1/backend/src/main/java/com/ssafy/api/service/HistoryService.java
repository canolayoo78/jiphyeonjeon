/*
 * Decompiled with CFR 0.152.
 */
package com.ssafy.api.service;

import com.ssafy.api.response.ConferenceHistoryRes;
import java.util.List;

public interface HistoryService {
    public List<ConferenceHistoryRes> getHistoryList(String var1);
}

