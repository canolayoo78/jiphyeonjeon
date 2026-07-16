/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  com.querydsl.core.types.EntityPath
 *  com.querydsl.core.types.Predicate
 *  com.querydsl.jpa.impl.JPAQuery
 *  com.querydsl.jpa.impl.JPAQueryFactory
 *  org.springframework.beans.factory.annotation.Autowired
 *  org.springframework.stereotype.Repository
 */
package com.ssafy.db.repository;

import com.querydsl.core.types.EntityPath;
import com.querydsl.core.types.Predicate;
import com.querydsl.jpa.impl.JPAQuery;
import com.querydsl.jpa.impl.JPAQueryFactory;
import com.ssafy.db.entity.ConferenceHistory;
import com.ssafy.db.entity.QConferenceHistory;
import java.util.List;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Repository;

@Repository
public class ConferenceHistoryRepositorySupport {
    @Autowired
    private JPAQueryFactory jpaQueryFactory;
    private final QConferenceHistory qConferenceHistory = QConferenceHistory.conferenceHistory;

    public List<ConferenceHistory> findByUserId(Long userId) {
        return ((JPAQuery)((JPAQuery)this.jpaQueryFactory.selectFrom((EntityPath)this.qConferenceHistory).where((Predicate)this.qConferenceHistory.userId.eq(userId))).orderBy(this.qConferenceHistory.insertedTime.desc())).fetch();
    }
}

